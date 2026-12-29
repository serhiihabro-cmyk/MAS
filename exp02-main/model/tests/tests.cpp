#include "mas/model.hpp"
#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace mas;
static void check(bool ok,const char* what){if(!ok)throw std::runtime_error(what);}
static bool approx(double a,double b){return std::abs(a-b)<1e-9;}
static Config fixture(unsigned n=1,unsigned res=0){
    Config c;c.width=30;c.height=30;c.n=n;c.resources=res;c.noise=0;c.drag=0;c.dt=1;
    c.c0=c.cv=c.ca=0;c.morph_cost.fill(0);return c;
}
static Agent agent(unsigned id,Vec p,Vec v={}){
    Agent a;a.id=id;a.p=p;a.v=v;a.genome.w.fill(0);return a;
}
static void run(){
    {
        auto a=agent(0,{10,10});a.genome.m.fov=90;a.genome.m.range=5;
        check(visible(a,{15,10},{}),"exact sensor radius");
        check(!visible(a,{15.01,10},{}),"beyond sensor radius");
        check(!visible(a,{10,13},{}),"FOV rejection");
        check(visible(a,{13,13},{}),"exact FOV edge");
        check(!visible(a,{14,10},{{{12,10},.5}}),"occlusion");
        check(visible(a,{14,10},{{{12,10.6},.5}}),"clear line");
        auto b=agent(1,{14,10});b.genome.m.fov=90;
        check(visible(a,b.p,{})&&!visible(b,a.p,{}),"asymmetric directed perception");
    }
    {
        auto c=fixture();c.obstacles={{{11,10},.6}};
        auto a=agent(0,{10,10});a.genome.m.fov=90;
        auto o=observe(a,{a,agent(1,{14,10})},{{{14,10},true},{{8,10},true},{{10.1,10.1},false}},c);
        check(o.neighbors.empty()&&o.resources.empty()&&o.surfaces.size()==1,"only local unobstructed inputs");
    }
    {
        const RuleParams rules{3,5,{1,3,10,15,1,1},false};
        auto g=agent(0,{0,0}).genome;Observation o{};o.neighbors={{{1,0},{0,2}}};
        g.w[0]=1;check(control(g,o,rules).x<0,"separation direction");
        g.w={0,1,0,0,0,0};check(control(g,o,rules).y>0,"alignment direction");
        g.w={0,0,1,0,0,0};check(control(g,o,rules).x>0,"cohesion direction");
        g.w={0,0,0,1,0,0};o.resources={{3,0},{0,-1}};check(control(g,o,rules).y<0,"nearest resource");
        g.w={0,0,0,0,1,0};o.surfaces={{{1,0},1}};check(control(g,o,rules).x>0,"obstacle avoidance");
        g.w={0,0,0,0,0,1};o.wander=pi/2;check(approx(control(g,o,rules).y,g.m.amax),"exploration direction");
        g.w={1,1,1,1,1,1};check(control(g,o,rules).len()<=g.m.amax+eps,"combined acceleration bound");
        auto ablated=rules;ablated.social_off=true;g.w={1,1,1,0,0,0};
        check(approx(control(g,o,ablated).len(),0),"social ablation");
        o.wander=0;g.w={1,0,0,0,0,1};auto reduced=rules;reduced.social_scale=0;
        check(approx(control(g,o,reduced).x,g.m.amax/2),"fixed denominator retains exploration strength");
        reduced.social_scale=.5;
        check(approx(control(g,o,reduced).x,(control(g,o,rules).x+g.m.amax/2)/2),"half social contribution");
        g.w={1,1,1,0,0,0};o.neighbors.clear();check(approx(control(g,o,rules).len(),0),"no social input without neighbors");
    }
    {
        auto c=fixture();auto a=agent(0,{2,10},{-3,0});Simulation s(c,{a},{});s.step();
        check(approx(s.agents()[0].p.x,c.body),"impermeable boundary");
    }
    {
        auto c=fixture();c.obstacles={{{10,10},.7}};
        auto a=agent(0,{8,10},{3,0});Simulation s(c,{a},{});s.step();
        check(approx(s.agents()[0].p.x,8)&&approx(s.agents()[0].v.len(),0),"swept obstacle collision");
    }
    {
        auto c=fixture(2);auto a=agent(1,{7,10},{3,0}),b=agent(0,{11,10},{-3,0});
        Simulation s(c,{a,b},{}),r(c,{b,a},{});s.step();r.step();
        check(approx(s.agents()[0].p.x,11)&&approx(s.agents()[1].p.x,7),"swept no crossing");
        check(approx(s.agents()[0].p.x,r.agents()[0].p.x),"agent input order invariance");
    }
    {
        auto c=fixture(2);auto a=agent(0,{8,10},{0,1}),b=agent(1,{12,10},{0,1});a.genome.w[2]=1;b.genome.w[2]=1;
        a.genome.m.fov=360;b.genome.m.fov=360;
        Simulation s(c,{b,a},{});s.step();
        check(approx(s.agents()[0].p.x+s.agents()[1].p.x,20),"simultaneous symmetric controller updates");
        check(approx(s.metrics().polarization,1/std::hypot(1,.72)),"directed cohesion and normalized polarization");
    }
    {
        auto c=fixture(2,1);c.collect_radius=2;
        auto a=agent(7,{10,10}),b=agent(3,{12,10});a.genome.m.fov=b.genome.m.fov=360;
        Simulation s(c,{a,b},{{{11,10},true}});s.step();s.step();
        check(s.agents()[0].id==3&&s.agents()[0].collected==1&&s.agents()[1].collected==0,"resource tie and single pickup");
        check(s.metrics().resource_fraction==1&&s.metrics().q==.5,"resource throughput accounting");
    }
    {
        auto c=fixture();c.c0=.2;auto a=agent(0,{10,10},{1,0});a.energy=.1;
        Simulation s(c,{a},{});s.step();s.step();
        check(s.agents()[0].energy==0&&s.agents()[0].p.x==10&&s.metrics().active==0,"exhaustion stops motion");
        check(s.active_agent_steps()==1,"active exposure includes depletion tick, not following steps");
    }
    {
        auto c=fixture(4);c.cluster_radius=2;
        Simulation s(c,{agent(0,{3,3},{1,0}),agent(1,{4.5,3},{1,0}),
                        agent(2,{20,20},{1,0}),agent(3,{21.5,20},{1,0})},{});
        const auto m=s.metrics();
        check(m.clusters==2&&m.largest_cluster_share==.5&&approx(m.polarization,1),"known two-cluster polarized fixture");
    }
    {
        auto c=fixture();c.dt=.1;
        auto a=agent(0,{10,10},{2.99,0});a.genome.w[5]=1;
        Simulation s(c,{a},{});s.step();
        check(approx(s.agents()[0].v.len(),3)&&approx(s.agents()[0].p.x,10.3),"semi-implicit Euler and speed clip");
    }
    {
        auto c=fixture(2);c.near_radius=2.1;
        Simulation s(c,{agent(0,{8,10},{1,0}),agent(1,{11,10})},{});s.step();
        check(approx(s.metrics().contact_rate,.5)&&approx(s.metrics().near_rate,1),"normalized contact onset");
    }
    {
        auto c=fixture();Simulation s(c,{agent(0,{8,10})},{});s.step();
        check(s.metrics().zero_neighbor_fraction==1&&s.metrics().cumulative_isolation==1,"isolation diagnostics");
    }
    {
        auto c=fixture();c.dt=0;
        bool rejected=false;try{Simulation bad(c);}catch(const std::invalid_argument&){rejected=true;}
        check(rejected,"reject invalid timestep");
    }
}
int main(){try{run();std::cout<<"14 model test cases passed\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}

