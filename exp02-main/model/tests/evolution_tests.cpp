#include "mas/evolution.hpp"
#include <cmath>
#include <iostream>
#include <numeric>
#include <set>
#include <stdexcept>
using namespace mas;
using namespace mas::evo;
static void check(bool value,const char* what){if(!value)throw std::runtime_error(what);}
int main() try {
    const Params p;
    const auto base=encode(Genome{});
    check(encode(decode(base))==base,"baseline encoding");
    check(std::abs(fitness({5,100,5},p)-.65)<1e-12,"fitness formula");
    std::set<std::uint64_t> namespaces;
    for(unsigned r=1;r<=4;++r) for(unsigned i=0;i<50;++i)check(namespaces.insert(derive(91,r,i)).second,"independent namespace");
    for(auto mode:{Mode::A,Mode::B,Mode::C,Mode::D}){
        auto pop=initialize(base,20,mode,p,1);
        check(pop==initialize(base,20,mode,p,1),"initial reproduction");
        check((pop[1]!=base)==(mode!=Mode::A),"initial active variation");
        for(unsigned g=0;g<8;++g){
            std::vector<double> scores(pop.size());std::iota(scores.begin(),scores.end(),0.);
            auto next=reproduce(pop,scores,base,mode,p,g);
            check(next==reproduce(pop,scores,base,mode,p,g),"seeded operators");
            check(next[0]==pop.back(),"elitism");
            for(const auto& i:next) for(std::size_t k=0;k<i.size();++k)
                check(i[k]>=0&&i[k]<=1&&(enabled(mode,k)||i[k]==base[k]),"mask invariant");
            pop=next;
        }
    }
    Config c;c.n=12;c.resources=24;c.steps=100;c.width=c.height=20;
    auto pop=initialize(base,c.n,Mode::D,p,7);
    auto e=evaluate(c,pop,9), e2=evaluate(c,pop,9);double collected=0, contacts=0;
    for(std::size_t i=0;i<pop.size();++i){
        const auto a=e.individual[i],b=e2.individual[i];
        check(a.collected==b.collected&&a.contacts==b.contacts&&a.spent==b.spent,"repeated episode");
        check(a.spent>=0&&a.spent<=c.energy,"energy ledger");
        collected+=a.collected;contacts+=a.contacts;
    }
    check(collected==e.group.collected,"resource ledger");
    check(std::abs(contacts/2-e.group.contact_rate*c.n*c.dt*c.steps)<1e-9,"contact ledger");
    check(contacts>0,"non-vacuous contacts");
    std::cout<<"Evolution invariants passed\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
