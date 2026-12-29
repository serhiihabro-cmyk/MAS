#include "mas/model.hpp"
#include <algorithm>
#include <limits>
namespace mas {
static double segment_distance(Vec p,Vec end,Vec center) {
    Vec d=end-p; double len=d.dot(d);
    const double t=len>eps?std::clamp((center-p).dot(d)/len,0.,1.):0.;
    return (p+d*t-center).len();
}
bool visible(const Agent& a,Vec p,const std::vector<Circle>& obstacles,int ignore) {
    Vec d=p-a.p; double n=d.len();
    if(n>a.genome.m.range+eps) return false;
    if(n>eps && a.genome.m.fov<360 &&
       heading(a.direction).dot(d)/n+eps<std::cos(a.genome.m.fov*pi/360)) return false;
    for(std::size_t k=0;k<obstacles.size();++k)
        if(static_cast<int>(k)!=ignore && segment_distance(a.p,p,obstacles[k].p)<obstacles[k].r-eps) return false;
    return true;
}
Observation observe(const Agent& a,const std::vector<Agent>& agents,const std::vector<Resource>& resources,const Config& c){
    Observation o{a.v,a.wander,{},{},{}};
    for(const auto& b:agents)
        if(a.id!=b.id && visible(a,b.p,c.obstacles)) o.neighbors.push_back({b.p-a.p,b.v});
    for(const auto& r:resources)
        if(r.available && visible(a,r.p,c.obstacles)) o.resources.push_back(r.p-a.p);
    const auto surface=[&](Vec n,double d,Vec point,int ignore=-1){
        if(d<c.avoidance && visible(a,point,c.obstacles,ignore)) o.surfaces.push_back({n,d});
    };
    surface({1,0},a.p.x,{0,a.p.y}); surface({-1,0},c.width-a.p.x,{c.width,a.p.y});
    surface({0,1},a.p.y,{a.p.x,0}); surface({0,-1},c.height-a.p.y,{a.p.x,c.height});
    for(std::size_t i=0;i<c.obstacles.size();++i){
        const auto& b=c.obstacles[i]; Vec rel=a.p-b.p;
        surface(rel.unit(),rel.len()-b.r,b.p+rel.unit()*b.r,static_cast<int>(i));
    }
    return o;
}
Vec control(const Genome& g,const Observation& o,const RuleParams& c) {
    std::array<Vec,6> f{};
    for(const auto& b:o.neighbors){
        const double d=b.relative.len();
        if(d>eps && d<c.separation) f[0]=f[0]-b.relative.unit()*(1-d/c.separation);
        f[1]=f[1]+b.velocity; f[2]=f[2]+b.relative;
    }
    if(!o.neighbors.empty()){
        const auto n=static_cast<double>(o.neighbors.size());
        f[1]=f[1]/n-o.velocity; f[2]=f[2]/n;
    }
    double best=std::numeric_limits<double>::infinity();
    for(Vec v:o.resources) if(double d=v.dot(v);d<best){f[3]=v;best=d;}
    for(const auto& s:o.surfaces) f[4]=f[4]+s.normal*std::clamp(1-s.distance/c.avoidance,0.,1.);
    f[5]=heading(o.wander);
    Vec u{};double weight=0;
    for(std::size_t k=0;k<f.size();++k){
        if(c.social_off && k<3) continue;
        const auto w=g.w[k];
        const auto effective=w*(k<3?c.social_scale:1.);
        u=u+f[k]*(effective/std::max(c.scales[k],f[k].len()));weight+=w;
    }
    return u*(g.m.amax/std::max(eps,weight));
}
double power(const Agent& a,Vec u,const Config& c) {
    const auto m=a.genome.m;
    const std::array<double,4> z{(m.range-5)/25,(m.fov-60)/300,(m.vmax-1)/4,(m.amax-.5)/2.5};
    double result=c.c0+c.cv*a.v.dot(a.v)+c.ca*u.dot(u);
    for(std::size_t i=0;i<z.size();++i) result+=c.morph_cost[i]*z[i]*z[i];
    return result;
}
}

