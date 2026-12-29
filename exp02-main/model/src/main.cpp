#include "mas/model.hpp"
#include <algorithm>
#include <charconv>
#include <cctype>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>

using namespace mas;
namespace fs=std::filesystem;
using Fields=std::map<std::string,std::string>;
static Fields read_config(const fs::path& path){
    std::ifstream in(path);
    if(!in) throw std::runtime_error("cannot read "+path.string());
    std::ostringstream buf;buf<<in.rdbuf();const auto s=buf.str();
    std::size_t p=0;
    const auto skip=[&]{while(p<s.size()&&std::isspace(static_cast<unsigned char>(s[p])))++p;};
    const auto take=[&](char ch){skip();if(p<s.size()&&s[p]==ch){++p;return true;}return false;};
    const auto need=[&](char ch){if(!take(ch))throw std::runtime_error("invalid config JSON at byte "+std::to_string(p));};
    Fields fields; need('{');
    if(!take('}')){
        do{
            need('"');const auto start=p;
            while(p<s.size()&&(std::isalnum(static_cast<unsigned char>(s[p]))||s[p]=='_'))++p;
            if(p==start||p==s.size()||s[p]!='"') throw std::runtime_error("invalid config key");
            auto key=s.substr(start,p-start);++p;need(':');skip();
            const auto v=p;
            while(p<s.size()&&!std::isspace(static_cast<unsigned char>(s[p]))&&s[p]!=','&&s[p]!='}')++p;
            if(p==v||!fields.emplace(std::move(key),s.substr(v,p-v)).second)
                throw std::runtime_error("empty value or duplicate config key");
        }while(take(','));
        need('}');
    }
    skip();if(p!=s.size())throw std::runtime_error("trailing content in config JSON");
    return fields;
}
template<class T> static T number(std::string_view s){
    T x{};auto r=std::from_chars(s.data(),s.data()+s.size(),x);
    if(r.ec!=std::errc{}||r.ptr!=s.data()+s.size())throw std::runtime_error("invalid number: "+std::string(s));
    return x;
}
static bool boolean(std::string_view s){
    if(s=="true")return true;
    if(s=="false")return false;
    throw std::runtime_error("expected true or false");
}
template<class F> static void fields(Config& c,bool& obstacle_demo,F emit){
    emit("agents",c.n); emit("resources",c.resources);emit("steps",c.steps);emit("interval",c.interval);emit("seed",c.seed);
    emit("width",c.width);emit("height",c.height);emit("dt",c.dt);emit("body_radius",c.body);
    emit("energy",c.energy);emit("drag",c.drag);emit("sensor_radius",c.genome.m.range);emit("fov",c.genome.m.fov);
    emit("vmax",c.genome.m.vmax);emit("amax",c.genome.m.amax);
    emit("separation",c.separation);emit("avoidance",c.avoidance);emit("collect_radius",c.collect_radius);
    emit("cluster_radius",c.cluster_radius);emit("near_radius",c.near_radius);emit("wander_noise",c.noise);
    emit("c0",c.c0);emit("cv",c.cv);emit("ca",c.ca);
    const std::array<std::string,6> names{"separation","alignment","cohesion","foraging","avoidance","exploration"};
    for(std::size_t i=0;i<names.size();++i){emit("w_"+names[i],c.genome.w[i]);emit("scale_"+names[i],c.scales[i]);}
    for(std::size_t i=0;i<c.morph_cost.size();++i) emit("morph_cost_"+std::to_string(i),c.morph_cost[i]);
    emit("social_scale",c.social_scale);emit("clustered",c.clustered);emit("social_off",c.social_off);emit("obstacle_demo",obstacle_demo);
}
static void apply(Config& c,bool& obstacles,Fields map){
    fields(c,obstacles,[&](std::string key,auto& x){
        using T=std::remove_reference_t<decltype(x)>;
        if(auto it=map.find(key);it!=map.end()){
            if constexpr(std::is_same_v<T,bool>)x=boolean(it->second);else x=number<T>(it->second);
            map.erase(it);
        }
    });
    if(!map.empty())throw std::runtime_error("unknown scenario field: "+map.begin()->first);
}
static std::ofstream output(const fs::path& path){
    std::ofstream s(path);if(!s)throw std::runtime_error("cannot open "+path.string());
    s.exceptions(std::ios::badbit|std::ios::failbit);
    s<<std::setprecision(17)<<std::boolalpha;return s;
}
static void csv(std::ostream& o,const Simulation& sim,double dt){
    const auto m=sim.metrics();o<<sim.tick()<<','<<sim.tick()*dt<<','<<m.active<<','<<m.supplied<<','<<m.collected<<','
        <<m.q<<','<<m.polarization<<','<<m.compactness<<','<<m.clusters<<','<<m.largest_cluster_share<<','
        <<m.near_rate<<','<<m.contact_rate<<','<<m.resource_fraction<<','<<m.mean_degree<<','<<m.zero_neighbor_fraction<<','<<m.cumulative_isolation<<'\n';
}
static int run(int argc,char** argv){
    Config c;bool obstacles=false,trajectory=false;fs::path cfg;fs::path out="run";Fields overrides;
    for(int i=1;i<argc;++i){
        const std::string key=argv[i];
        if(key=="--help"){
            std::cout<<"mas_cli [--config config.json] [--output new-directory] [--trajectory]\n"
                <<"        [--seed N] [--agents N] [--resources N] [--steps N]\n"
                <<"        [--clustered] [--obstacle-demo] [--social-off]\n";
            return 0;
        }
        if(key=="--trajectory"){trajectory=true;continue;}
        if(key=="--social-off"){overrides["social_off"]="true";continue;}
        if(key=="--obstacle-demo"){overrides["obstacle_demo"]="true";continue;}
        if(key=="--clustered"){overrides["clustered"]="true";continue;}
        if(key!="--config"&&key!="--output"&&key!="--seed"&&key!="--steps"&&key!="--agents"&&key!="--resources")
            throw std::runtime_error("unknown option "+key);
        if(++i==argc)throw std::runtime_error("missing value for "+key);
        const std::string value=argv[i]; if(key=="--config")cfg=value;else if(key=="--output")out=value;else overrides[key.substr(2)]=value;
    }
    if(!cfg.empty())apply(c,obstacles,read_config(cfg));
    apply(c,obstacles,overrides);
    if(obstacles){
        const double r=.06*std::min(c.width,c.height);
        c.obstacles={{{.33*c.width,.45*c.height},r},{{.65*c.width,.58*c.height},r}};
    }
    Simulation sim(c);
    if(fs::exists(out)||!fs::create_directories(out))throw std::runtime_error("output directory must not exist: "+out.string());
    {
        auto s=output(out/"config.json");s<<"{\n";bool first=true;
        fields(c,obstacles,[&](const std::string& k,const auto& v){if(!first)s<<",\n";first=false;s<<"  \""<<k<<"\": "<<v;});
        s<<"\n}\n";s.close();
    }
    auto ts=output(out/"timeseries.csv");
    ts<<"step,time_s,active,supplied,collected,q_per_s,polarization,compactness,components,largest_cluster_share,near_pair_step_fraction,contact_entries_per_agent_s,resource_fraction,mean_visible_neighbors,zero_neighbor_fraction,cumulative_isolation\n";
    std::ofstream tracks;
    if(trajectory){
        tracks=output(out/"trajectories.csv");tracks<<"step,id,x,y,vx,vy,heading_rad,energy,collected\n";
        auto world=output(out/"world.csv");world<<"type,x,y,radius\n";
        for(const auto& r:sim.resources()) world<<"resource,"<<r.p.x<<','<<r.p.y<<",0\n";
        for(const auto& b:c.obstacles) world<<"obstacle,"<<b.p.x<<','<<b.p.y<<','<<b.r<<'\n';
        world.close();
    }
    const auto sample=[&]{
        csv(ts,sim,c.dt);
        if(trajectory)for(const auto& a:sim.agents())
            tracks<<sim.tick()<<','<<a.id<<','<<a.p.x<<','<<a.p.y<<','<<a.v.x<<','<<a.v.y<<','
                <<a.direction<<','<<a.energy<<','<<a.collected<<'\n';
    };
    sample();
    for(unsigned i=0;i<c.steps;++i){sim.step();if(sim.tick()%c.interval==0||sim.tick()==c.steps)sample();}
    ts.close();if(trajectory)tracks.close();
    const auto m=sim.metrics();
    {
        auto s=output(out/"summary.json");
        s<<"{\n  \"steps\": "<<sim.tick()<<",\n  \"duration_s\": "<<sim.tick()*c.dt
         <<",\n  \"collected\": "<<m.collected<<",\n  \"supplied\": "<<m.supplied<<",\n  \"q_per_s\": "<<m.q
         <<",\n  \"resource_fraction\": "<<m.resource_fraction<<",\n  \"cumulative_isolation\": "<<m.cumulative_isolation
         <<",\n  \"final_polarization\": "<<m.polarization<<",\n  \"final_components\": "<<m.clusters<<"\n}\n";s.close();
    }
    {
        auto s=output(out/"metadata.json");s<<"{\"model\":\"0.1.1\",\"phase\":\"MVP-1-3-pilot\",\"seed\":"<<c.seed
            <<",\"trajectory\":"<<trajectory<<",\"status\":\"complete\"}\n";s.close();
    }
    std::cout<<"Completed "<<sim.tick()<<" steps; collected "<<m.collected<<'/'<<m.supplied<<" resources; output: "<<out.string()<<'\n';
    return 0;
}
int main(int argc,char** argv){try{return run(argc,argv);}catch(const std::exception& e){std::cerr<<"Error: "<<e.what()<<'\n';return EXIT_FAILURE;}}

