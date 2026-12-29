#include "mas/evolution.hpp"
#include <algorithm>
#include <numeric>
#include <stdexcept>

namespace mas::evo {
namespace {
constexpr std::array<double,4> zero{5,60,1,.5}, span{25,300,4,2.5};
double bounded(double x){return std::clamp(x,0.,1.);}
bool prob(double x){return x>=0&&x<=1;}
bool positive(double x){return std::isfinite(x)&&x>0;}
bool nonnegative(double x){return std::isfinite(x)&&x>=0;}
double random01(std::mt19937_64& r){return static_cast<double>(r()>>11)*0x1.0p-53;}
}
void Params::validate() const {
    if(!nonnegative(beta_energy)||!nonnegative(beta_contact)||!positive(q_ref)||
       !positive(energy_ref)||!positive(contact_ref)||!nonnegative(initial_sd)||
       !nonnegative(mutation_sd)||!prob(mutation_probability)||!prob(crossover_probability)||
       !prob(elite_fraction)||!tournament) throw std::invalid_argument("invalid evolution parameters");
}
Genome decode(const Genes& g){
    if(!std::all_of(g.begin(),g.end(),prob)) throw std::invalid_argument("gene outside [0,1]");
    Genome out;
    out.m={zero[0]+span[0]*g[0],zero[1]+span[1]*g[1],zero[2]+span[2]*g[2],zero[3]+span[3]*g[3]};
    std::copy(g.begin()+4,g.end(),out.w.begin());return out;
}
Genes encode(const Genome& g){
    Genes out{(g.m.range-zero[0])/span[0],(g.m.fov-zero[1])/span[1],(g.m.vmax-zero[2])/span[2],(g.m.amax-zero[3])/span[3]};
    std::copy(g.w.begin(),g.w.end(),out.begin()+4);return out;
}
bool enabled(Mode mode,std::size_t i) {
    if(i>=10) throw std::out_of_range("gene index");
    return i<4?(mode==Mode::C||mode==Mode::D):(mode==Mode::B||mode==Mode::D);
}
std::uint64_t derive(std::uint64_t block,std::uint64_t role,std::uint64_t index){
    if(block>0xffffffffULL || role>0xff || index>0xffffffULL) throw std::invalid_argument("seed namespace overflow");
    std::uint64_t z=(block<<32)|(role<<24)|index;
    z+=0x9e3779b97f4a7c15ULL;
    z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
    z=(z^(z>>27))*0x94d049bb133111ebULL;
    return z^(z>>31);
}
double fitness(Outcome x,const Params& p){
    return x.collected/p.q_ref-p.beta_energy*x.spent/p.energy_ref-p.beta_contact*x.contacts/p.contact_ref;
}
Population initialize(const Genes& base,unsigned n,Mode mode,const Params& p,std::uint64_t seed){
    p.validate();decode(base);
    if(!n)throw std::invalid_argument("empty population");
    Population pop(n,base);
    std::mt19937_64 rng(seed);std::normal_distribution<double> z;
    for(unsigned i=1;i<n;++i) for(std::size_t k=0;k<base.size();++k){
        double value=bounded(base[k]+p.initial_sd*z(rng));
        if(enabled(mode,k)) pop[i][k]=value;
    }
    return pop;
}
Population reproduce(const Population& pop,const std::vector<double>& score,const Genes& base,
                      Mode mode,const Params& p,std::uint64_t seed){
    p.validate();decode(base);
    const auto n=pop.size();
    if(!n||score.size()!=n) throw std::invalid_argument("population/score size mismatch");
    for(std::size_t i=0;i<n;++i){
        decode(pop[i]);
        if(!std::isfinite(score[i]))throw std::invalid_argument("nonfinite fitness");
        for(std::size_t k=0;k<base.size();++k)
            if(!enabled(mode,k)&&pop[i][k]!=base[k])throw std::invalid_argument("inactive gene not fixed");
    }
    if(mode==Mode::A) return Population(n,base);
    std::mt19937_64 rng(seed);std::normal_distribution<double> z;
    std::vector<std::size_t> rank(n);
    std::iota(rank.begin(),rank.end(),std::size_t{});
    std::shuffle(rank.begin(),rank.end(),rng);
    std::stable_sort(rank.begin(),rank.end(),[&](auto a,auto b){return score[a]>score[b];});
    const auto tournament=[&]{
        std::uniform_int_distribution<std::size_t> draw(0,n-1);
        auto best=draw(rng);
        for(unsigned i=1;i<p.tournament;++i){auto j=draw(rng);if(score[j]>score[best])best=j;}
        return best;
    };
    Population next;next.reserve(n);
    const auto elite=static_cast<std::size_t>(std::ceil(p.elite_fraction*n));
    for(std::size_t i=0;i<elite;++i)next.push_back(pop[rank[i]]);
    while(next.size()<n){
        auto a=tournament(),b=tournament();
        bool cross=random01(rng)<p.crossover_probability;
        Genes child=base;
        for(std::size_t k=0;k<base.size();++k){
            double lambda=random01(rng);
            bool mutate=random01(rng)<p.mutation_probability;
            double delta=p.mutation_sd*z(rng);
            if(enabled(mode,k))child[k]=bounded((cross?lambda*pop[a][k]+(1-lambda)*pop[b][k]:pop[a][k])+(mutate?delta:0.));
        }
        next.push_back(child);
    }
    return next;
}
Evaluation evaluate(Config c,const Population& pop,std::uint64_t environment_seed){
    if(pop.size()!=c.n)throw std::invalid_argument("population differs from scenario");
    c.seed=environment_seed;
    std::vector<std::size_t> order(pop.size());
    std::iota(order.begin(),order.end(),std::size_t{});
    std::mt19937_64 shuffle_rng(environment_seed^0x24aeb3f7072b1a91ULL);
    std::shuffle(order.begin(),order.end(),shuffle_rng);
    std::vector<Genome> decoded;decoded.reserve(pop.size());
    for(auto i:order)decoded.push_back(decode(pop[i]));
    Simulation sim(c,decoded);
    for(unsigned i=0;i<c.steps;++i)sim.step();
    Evaluation e{{},sim.metrics(),c.energy,sim.active_agent_steps()};e.individual.resize(pop.size());
    for(std::size_t i=0;i<pop.size();++i){
        const auto& a=sim.agents()[i];
        e.min_energy=std::min(e.min_energy,a.energy);
        e.individual[order[i]]={double(a.collected),c.energy-a.energy,double(a.contacts)};
    }
    return e;
}
}
