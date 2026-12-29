#include "mas/evolution.hpp"
#include <algorithm>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <set>
#include <stdexcept>
#include <string_view>

namespace fs=std::filesystem;
using namespace mas;
using namespace mas::evo;
namespace {
template<class T> T num(std::string_view s) {
    T x{};auto r=std::from_chars(s.data(),s.data()+s.size(),x);
    if(r.ec!=std::errc{}||r.ptr!=s.data()+s.size())throw std::invalid_argument("invalid number");
    return x;
}
std::ofstream stream(fs::path p){
    std::ofstream o(p);if(!o)throw std::runtime_error("cannot open "+p.string());
    o.exceptions(std::ios::failbit|std::ios::badbit);o<<std::setprecision(17);return o;
}
struct Options{
    Config c;
    Params p;
    Mode mode{Mode::D};
    unsigned generations{8},train{2},test{3};
    std::uint64_t block{1};
    fs::path out{"evolution_run"},population_in;
    unsigned start{},until{};
};
Options parse(int argc,char** argv){
    Options o;
    for(int i=1;i<argc;++i){
        const std::string_view k=argv[i];
        if(++i>=argc) throw std::invalid_argument("missing value for "+std::string(k));
        const std::string_view v=argv[i];
        if(k=="--block")o.block=num<std::uint64_t>(v);
        else if(k=="--mode"){
            if(v.size()!=1||v[0]<'A'||v[0]>'D')throw std::invalid_argument("mode must be A, B, C or D");
            o.mode=static_cast<Mode>(v[0]-'A');
        }
        else if(k=="--generations")o.generations=num<unsigned>(v);
        else if(k=="--train")o.train=num<unsigned>(v);
        else if(k=="--test")o.test=num<unsigned>(v);
        else if(k=="--steps")o.c.steps=num<unsigned>(v);
        else if(k=="--agents")o.c.n=num<unsigned>(v);
        else if(k=="--beta-e")o.p.beta_energy=num<double>(v);
        else if(k=="--beta-c")o.p.beta_contact=num<double>(v);
        else if(k=="--output")o.out=std::string(v);
        else if(k=="--start")o.start=num<unsigned>(v);
        else if(k=="--until")o.until=num<unsigned>(v);
        else if(k=="--population-in")o.population_in=std::string(v);
        else throw std::invalid_argument("unknown option "+std::string(k));
    }
    if(!o.generations||!o.train||!o.test||std::uint64_t(o.generations)*o.train>0xffffffULL||o.test>0xffffffU)
        throw std::invalid_argument("invalid episode budget");
    if(!o.until)o.until=o.generations;
    if(o.start>=o.until||o.until>o.generations||(o.start>0)!=(!o.population_in.empty()))
        throw std::invalid_argument("invalid generation slice");
    (void)derive(o.block,0,0);
    o.c.validate();o.p.validate();return o;
}
Outcome total(const Evaluation& e){
    return std::accumulate(e.individual.begin(),e.individual.end(),Outcome{},[](Outcome a,Outcome b){return a+=b;});
}
void group_row(std::ostream& out,std::string_view phase,unsigned gen,unsigned replicate,std::uint64_t seed,const Evaluation& e){
    auto a=total(e);auto x=a/double(e.individual.size());const auto& m=e.group;
    out<<phase<<','<<gen<<','<<replicate<<','<<seed<<','<<m.q<<','<<m.resource_fraction<<','
       <<x.spent<<','<<a.contacts/2<<','<<m.contact_rate<<','<<m.polarization<<','<<m.clusters<<','<<m.cumulative_isolation<<','<<e.min_energy<<','<<e.individual.size()-m.active<<','<<e.active_steps<<','<<m.near_rate<<'\n';
}
}
int main(int argc,char** argv) try{
    if(argc==2&&std::string_view(argv[1])=="--help"){
        std::cout<<"mas_evolve [--mode A|B|C|D] [--block N] [--generations N] [--train N] [--test N]\n"
          <<"           [--steps N] [--agents N] [--beta-e X] [--beta-c X] [--output new-directory]\n"
          <<"           [--start N --until N --population-in PATH]\n";
        return 0;
    }
    auto o=parse(argc,argv);
    auto base=encode(o.c.genome);
    const auto initial=initialize(base,o.c.n,o.mode,o.p,derive(o.block,1,0));
    auto pop=initial;
    if(o.start){
        std::ifstream in(o.population_in);
        if(!in)throw std::runtime_error("missing resume population");
        for(auto& individual:pop)for(auto& x:individual){
            std::string token;
            if(!(in>>token))throw std::runtime_error("short resume population");
            x=num<double>(token);
            if(!(x>=0&&x<=1))throw std::runtime_error("invalid resume gene");
        }
        std::string extra;
        if(in>>extra)throw std::runtime_error("extra resume genes");
    }
    const char mode=static_cast<char>('A'+static_cast<int>(o.mode));
    if(fs::exists(o.out)||!fs::create_directories(o.out))throw std::runtime_error("output must be a new directory");
    auto eval=stream(o.out/"episodes.csv");
    eval<<"phase,generation,replicate,world_seed,q,resource_fraction,mean_energy_spent,contact_events,contact_rate,final_polarization,final_clusters,cumulative_isolation,min_remaining_energy,depleted_agents,active_agent_steps,near_pair_step_fraction\n";
    auto gen=stream(o.out/"generations.csv");
    gen<<"generation,individual,collected,energy_spent,contacts,q_term,energy_term,contact_term,fitness\n";
    const auto pop_file=o.out/"genomes.csv";
    auto genomes=stream(pop_file);
    genomes<<"generation,individual,m_range,m_fov,m_vmax,m_amax,s_separation,s_alignment,s_cohesion,s_foraging,s_avoidance,s_exploration\n";
    auto held=stream(o.out/"heldout_individuals.csv");
    held<<"phase,replicate,individual,collected,energy_spent,contacts\n";
    const auto write_pop=[&](unsigned g){
        for(std::size_t i=0;i<pop.size();++i){
            genomes<<g<<','<<i;
            for(double x:pop[i])genomes<<','<<x;
            genomes<<'\n';
        }
    };
    for(unsigned g=o.start;g<o.until;++g){
        write_pop(g);
        std::vector<Outcome> stats(pop.size());
        for(unsigned j=0;j<o.train;++j){
            const auto seed=derive(o.block,2,g*o.train+j);
            const auto e=evaluate(o.c,pop,seed);
            group_row(eval,"train",g,j,seed,e);
            for(std::size_t i=0;i<pop.size();++i)stats[i]+=e.individual[i];
        }
        std::vector<double> scores; scores.reserve(pop.size());
        for(std::size_t i=0;i<stats.size();++i){
            auto x=stats[i]/o.train;
            const auto score=fitness(x,o.p);scores.push_back(score);
            gen<<g<<','<<i<<','<<x.collected<<','<<x.spent<<','<<x.contacts<<','<<x.collected/o.p.q_ref<<','
               <<o.p.beta_energy*x.spent/o.p.energy_ref<<','<<o.p.beta_contact*x.contacts/o.p.contact_ref<<','<<score<<'\n';
        }
        pop=reproduce(pop,scores,base,o.mode,o.p,derive(o.block,3,g));
    }
    write_pop(o.until);
    for(unsigned j=0;o.until==o.generations&&j<o.test;++j){
        const auto seed=derive(o.block,4,j);
        for(bool after:{false,true}){
            const auto phase=after?"holdout_final":"holdout_initial";
            const auto e=evaluate(o.c,after?pop:initial,seed);
            group_row(eval,phase,after?o.generations:0,j,seed,e);
            for(std::size_t i=0;i<e.individual.size();++i){
                const auto a=e.individual[i];
                held<<phase<<','<<j<<','<<i<<','<<a.collected<<','<<a.spent<<','<<a.contacts<<'\n';
            }
        }
    }
    eval.close();gen.close();genomes.close();held.close();
    auto meta=stream(o.out/"metadata.json");
    meta<<"{\n  \"model\": \"0.2.1\",\n  \"status\": \"complete\",\n  \"mode\": \""<<mode
        <<"\",\n  \"block\": "<<o.block<<",\n  \"agents\": "<<o.c.n<<",\n  \"generations\": "<<o.generations
        <<",\n  \"train_replicates\": "<<o.train<<",\n  \"holdout_replicates\": "<<o.test
        <<",\n  \"steps\": "<<o.c.steps<<",\n  \"dt\": "<<o.c.dt
        <<",\n  \"width\": "<<o.c.width<<",\n  \"height\": "<<o.c.height<<",\n  \"resources\": "<<o.c.resources
        <<",\n  \"beta_energy\": "<<o.p.beta_energy<<",\n  \"beta_contact\": "<<o.p.beta_contact
        <<",\n  \"q_ref\": "<<o.p.q_ref<<",\n  \"energy_ref\": "<<o.p.energy_ref
        <<",\n  \"contact_ref\": "<<o.p.contact_ref<<",\n  \"initial_sd\": "<<o.p.initial_sd
        <<",\n  \"mutation_probability\": "<<o.p.mutation_probability<<",\n  \"mutation_sd\": "<<o.p.mutation_sd
        <<",\n  \"crossover_probability\": "<<o.p.crossover_probability<<",\n  \"elite_fraction\": "<<o.p.elite_fraction
        <<",\n  \"tournament\": "<<o.p.tournament<<",\n  \"seed_scheme\": \"splitmix64-ns-v1\"\n}\n";meta.close();
    std::cout<<"Completed mode "<<mode<<" block "<<o.block<<"\n";
    return 0;
}catch(const std::exception& e){std::cerr<<"Error: "<<e.what()<<'\n';return 1;}
