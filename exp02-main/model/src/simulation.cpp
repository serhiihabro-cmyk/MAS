#include "mas/model.hpp"
#include <algorithm>
#include <numeric>
#include <stdexcept>
#include <utility>

namespace mas {
static bool finite(Vec v){return std::isfinite(v.x)&&std::isfinite(v.y);}
static bool valid_genome(const Genome& g) {
    const auto& m=g.m;
    return m.range>=5 && m.range<=30 && m.fov>=60 && m.fov<=360 &&
           m.vmax>=1 && m.vmax<=5 && m.amax>=.5 && m.amax<=3 &&
           std::all_of(g.w.begin(),g.w.end(),[](double w){return w>=0 && w<=1;});
}
static double swept_distance(Vec p,Vec q){
    const auto d=q-p; const double len=d.dot(d);
    return len>eps*eps?(p+d*std::clamp(-p.dot(d)/len,0.,1.)).len():p.len();
}
static bool inside(Vec p,const Config& c,double margin) {
    return finite(p)&&p.x>=margin&&p.y>=margin&&p.x<=c.width-margin&&p.y<=c.height-margin;
}
static bool clear(Vec p,const Config& c,double margin){
    if(!inside(p,c,margin)) return false;
    for(const auto& b:c.obstacles) if((p-b.p).len()<b.r+margin-eps) return false;
    return true;
}
void Config::validate() const {
    const auto positive=[](double x){return std::isfinite(x)&&x>0;};
    const auto nonnegative=[](double x){return std::isfinite(x)&&x>=0;};
    if(n<1||n>5000||resources>100000||steps<1||interval<1||
       !positive(body)||!positive(width)||!positive(height)||width<=2*body||height<=2*body||
       !positive(dt)||!nonnegative(energy)||!nonnegative(drag)||!nonnegative(noise)||
       !(social_scale>=0&&social_scale<=1)||(social_off&&social_scale!=1)||
       !positive(separation)||!positive(avoidance)||!positive(collect_radius)||
       !positive(cluster_radius)||!positive(near_radius)||!nonnegative(c0)||!nonnegative(cv)||!nonnegative(ca)||
       !std::all_of(scales.begin(),scales.end(),positive)||
       !std::all_of(morph_cost.begin(),morph_cost.end(),nonnegative)||!valid_genome(genome))
        throw std::invalid_argument("invalid scenario configuration");
    for(const auto& b:obstacles)
        if(!positive(b.r)||!inside(b.p,*this,b.r)) throw std::invalid_argument("obstacle outside world or invalid radius");
}
Simulation::Simulation(Config c):c_(std::move(c)),rng_(c_.seed) {
    c_.validate();
    const auto rand01=[&]{return static_cast<double>(rng_()>>11)*0x1.0p-53;};
    const auto sample=[&](double m){return Vec{m+(c_.width-2*m)*rand01(),m+(c_.height-2*m)*rand01()};};
    for(unsigned id=0;id<c_.n;++id){
        bool placed=false;
        for(int attempt=0;attempt<10000&&!placed;++attempt){
            const Vec p=sample(c_.body);
            if(!clear(p,c_,c_.body)) continue;
            if(std::any_of(agents_.begin(),agents_.end(),[&](const Agent& a){return (a.p-p).len()<2*c_.body;})) continue;
            const double angle=2*pi*rand01();
            agents_.push_back({id,c_.genome,p,{},angle,angle,c_.energy,0});placed=true;
        }
        if(!placed) throw std::runtime_error("cannot place population without overlaps");
    }
    std::array<Vec,4> centers{};
    for(auto& p:centers) p=sample(0);
    for(unsigned j=0;j<c_.resources;++j){
        bool placed=false;
        for(int attempt=0;attempt<10000&&!placed;++attempt){
            Vec p=sample(0);
            if(c_.clustered && rand01()<.8){
                const Vec center=centers[j%centers.size()];
                const auto sd=.06*std::min(c_.width,c_.height);
                p=center+Vec{normal_(rng_)*sd,normal_(rng_)*sd};
            }
            if(clear(p,c_,0)){resources_.push_back({p,true});placed=true;}
        }
        if(!placed) throw std::runtime_error("cannot place resources");
    }
    // Controller noise is independent of sampling effort during initialization.
    rng_.seed(c_.seed^UINT64_C(0x9e3779b97f4a7c15));normal_.reset();
    update_degrees();
}
Simulation::Simulation(Config c,const std::vector<Genome>& genomes):Simulation(std::move(c)){
    if(genomes.size()!=agents_.size()) throw std::invalid_argument("invalid genome count");
    for(std::size_t i=0;i<genomes.size();++i){
        if(!valid_genome(genomes[i])) throw std::invalid_argument("invalid genome");
        agents_[i].genome=genomes[i];
    }
    update_degrees();
}
Simulation::Simulation(Config c,std::vector<Agent> a,std::vector<Resource> r)
    :c_(std::move(c)),agents_(std::move(a)),resources_(std::move(r)),
     rng_(c_.seed^UINT64_C(0x9e3779b97f4a7c15)) {
    c_.validate();
    if(agents_.size()!=c_.n||resources_.size()!=c_.resources) throw std::invalid_argument("fixture size differs from configuration");
    std::sort(agents_.begin(),agents_.end(),[](const auto& a,const auto& b){return a.id<b.id;});
    for(std::size_t i=0;i<agents_.size();++i){
        const auto& a=agents_[i];
        if(!clear(a.p,c_,c_.body)||!finite(a.v)||a.v.len()>a.genome.m.vmax+eps||
           !std::isfinite(a.energy)||a.energy<0||!std::isfinite(a.direction)||!std::isfinite(a.wander)||
           !valid_genome(a.genome)||a.collected||(a.energy==0&&a.v.len()>eps)||(i&&a.id==agents_[i-1].id))
            throw std::invalid_argument("invalid initial agent");
        for(std::size_t j=0;j<i;++j)
            if((a.p-agents_[j].p).len()<2*c_.body-eps) throw std::invalid_argument("overlapping initial agents");
    }
    for(const auto& x:resources_) if(!x.available||!clear(x.p,c_,0)) throw std::invalid_argument("invalid initial resource");
    update_degrees();
}
void Simulation::update_degrees(){
    degree_.assign(agents_.size(),0);
    for(std::size_t i=0;i<agents_.size();++i){
        const auto& a=agents_[i]; if(a.energy<=0) continue;
        for(const auto& b:agents_) if(b.id!=a.id&&visible(a,b.p,c_.obstacles)) ++degree_[i];
    }
}
void Simulation::step() {
    const auto n=agents_.size();
    auto next=agents_;
    const RuleParams rules{c_.separation,c_.avoidance,c_.scales,c_.social_off,c_.social_scale};
    for(std::size_t i=0;i<n;++i){
        const auto& a=agents_[i]; auto& b=next[i];
        const double noise=normal_(rng_);  // same draw budget for every agent, including inactive agents
        if(a.energy<=0) {b.v={};continue;}
        ++active_steps_; if(degree_[i]==0) ++isolated_steps_;
        const auto u=control(a.genome,observe(a,agents_,resources_,c_),rules);
        b.energy=std::max(0.,a.energy-power(a,u,c_)*c_.dt);
        if(b.energy<=0){b.v={};continue;}
        b.wander=std::remainder(a.wander+c_.noise*std::sqrt(c_.dt)*noise,2*pi);
        b.v=clip(a.v+(u-a.v*c_.drag)*c_.dt,a.genome.m.vmax);
        b.p=a.p+b.v*c_.dt;
        // First resolve stationary barriers; then test synchronized trajectories between bodies.
        if(!inside(b.p,c_,c_.body)){
            b.p={std::clamp(b.p.x,c_.body,c_.width-c_.body),std::clamp(b.p.y,c_.body,c_.height-c_.body)};
            b.v=(b.p-a.p)/c_.dt; // effective velocity of the clamped movement
        }
        for(const auto& o:c_.obstacles){
            if(swept_distance(a.p-o.p,b.p-o.p)<o.r+c_.body-eps){b.p=a.p;b.v={};break;}
        }
    }
    // Simultaneous rollback. Repeat because restoring one old position can block another trajectory.
    std::vector<bool> halted(n,false);
    for(std::size_t i=0;i<n;++i) halted[i]=(next[i].p-agents_[i].p).len()<=eps;
    while(true){
        std::vector<bool> stop(n,false);
        for(std::size_t i=0;i<n;++i) for(std::size_t j=i+1;j<n;++j){
            if(halted[i]&&halted[j]) continue;
            if(swept_distance(agents_[i].p-agents_[j].p,next[i].p-next[j].p)<2*c_.body-eps){
                stop[i]=!halted[i];stop[j]=!halted[j];
            }
        }
        if(std::none_of(stop.begin(),stop.end(),[](bool b){return b;})) break;
        for(std::size_t i=0;i<n;++i) if(stop[i]){halted[i]=true; next[i].p=agents_[i].p;next[i].v={};}
    }
    for(std::size_t i=0;i<n;++i){
        auto& a=next[i];
        if(a.v.len()>eps) a.direction=std::atan2(a.v.y,a.v.x);
        for(std::size_t j=i+1;j<n;++j) {
            ++pair_opportunities_;
            const auto initial=agents_[i].p-agents_[j].p;
            if(swept_distance(initial,a.p-next[j].p)<c_.near_radius){
                ++close_pairs_; if(initial.len()>=c_.near_radius){++contact_entries_;++a.contacts;++next[j].contacts;}
            }
        }
    }
    for(auto& r:resources_) if(r.available){
        Agent* winner=nullptr;double best=c_.collect_radius;
        for(auto& a:next) if(a.energy>0){
            const double d=(a.p-r.p).len();
            if(d<=c_.collect_radius && (!winner||d<best-eps) && visible(a,r.p,c_.obstacles)){
                winner=&a;best=d;
            }
        }
        if(winner){++winner->collected;r.available=false;}
    }
    agents_.swap(next);++tick_; update_degrees();
}
Metrics Simulation::metrics() const {
    Metrics m; Vec center{}, alignment{}; unsigned moving=0,isolated=0;
    const auto n=agents_.size(); m.supplied=static_cast<unsigned>(resources_.size());
    for(std::size_t i=0;i<n;++i){
        const auto& a=agents_[i]; m.collected+=a.collected;center=center+a.p;
        if(a.energy>0){++m.active;m.mean_degree+=degree_[i];if(degree_[i]==0)++isolated;}
        if(a.energy>0&&a.v.len()>eps){alignment=alignment+a.v.unit();++moving;}
    }
    if(m.active){m.mean_degree/=m.active;m.zero_neighbor_fraction=static_cast<double>(isolated)/m.active;}
    if(active_steps_) m.cumulative_isolation=static_cast<double>(isolated_steps_)/active_steps_;
    if(m.supplied) m.resource_fraction=static_cast<double>(m.collected)/m.supplied;
    if(tick_) m.q=m.collected/(tick_*c_.dt);
    if(moving) m.polarization=alignment.len()/moving;
    if(tick_&&n) m.contact_rate=static_cast<double>(contact_entries_)/(n*tick_*c_.dt);
    if(pair_opportunities_)m.near_rate=static_cast<double>(close_pairs_)/pair_opportunities_;
    if(!n) return m;
    center=center/static_cast<double>(n);
    std::vector<std::size_t> parent(n),size(n,1); std::iota(parent.begin(),parent.end(),0);
    const auto root=[&](std::size_t x){while(x!=parent[x]){parent[x]=parent[parent[x]];x=parent[x];}return x;};
    m.clusters=static_cast<unsigned>(n);std::size_t largest=1;
    for(std::size_t i=0;i<n;++i){
        m.compactness+=(agents_[i].p-center).len();
        for(std::size_t j=i+1;j<n;++j) if((agents_[i].p-agents_[j].p).len()<=c_.cluster_radius){
            const auto a=root(i),b=root(j);
            if(a!=b){parent[b]=a;size[a]+=size[b];largest=std::max(largest,size[a]);--m.clusters;}
        }
    }
    m.compactness/=n;m.largest_cluster_share=static_cast<double>(largest)/n;
    return m;
}
}

