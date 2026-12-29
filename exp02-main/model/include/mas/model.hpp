#pragma once
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
#include <random>

namespace mas {
inline constexpr double pi=3.14159265358979323846, eps=1e-10;
struct Vec {
    double x{}, y{};
    Vec operator+(Vec b) const {return {x+b.x,y+b.y};}
    Vec operator-(Vec b) const {return {x-b.x,y-b.y};}
    Vec operator*(double k) const {return {x*k,y*k};}
    Vec operator/(double k) const {return *this*(1/k);}
    double dot(Vec b) const {return x*b.x+y*b.y;}
    double len() const {return std::hypot(x,y);}
    Vec unit() const {double n=len();return n>eps?*this/n:Vec{};}
};
inline Vec heading(double a){return {std::cos(a),std::sin(a)};}
inline Vec clip(Vec a,double b){const double n=a.len();return n>b?a*(b/n):a;}
struct Morphology {double range{20}, fov{180}, vmax{3}, amax{1.8};};
struct Genome {Morphology m; std::array<double,6> w{.75,.35,.25,.85,.8,.50};};
struct Agent {
    unsigned id{}; Genome genome; Vec p,v;
    double direction{},wander{},energy{100};
    unsigned collected{};
    std::uint64_t contacts{};
};
struct Circle {Vec p; double r;};
struct Resource {Vec p; bool available{true};};
struct Config {
    unsigned n{100}, resources{500}, steps{2000}, interval{10};
    std::uint64_t seed{42};
    double width{200},height{200},dt{.1},body{.5},energy{100},drag{.3};
    double separation{3},avoidance{5},collect_radius{1},cluster_radius{8},near_radius{1.5},noise{.65};
    double c0{.12},cv{.02},ca{.04};
    std::array<double,4> morph_cost{.04,.04,.04,.04};
    std::array<double,6> scales{1,3,10,15,1,1};
    Genome genome;
    double social_scale{1};
    bool clustered{false}, social_off{false};
    std::vector<Circle> obstacles;
    void validate() const;
};
struct Neighbor {Vec relative, velocity;};
struct Surface {Vec normal; double distance;};
struct Observation {
    Vec velocity; double wander{};
    std::vector<Neighbor> neighbors;
    std::vector<Vec> resources;
    std::vector<Surface> surfaces;
};
struct RuleParams {
    double separation, avoidance;
    std::array<double,6> scales;
    bool social_off;
    double social_scale{1};
};
bool visible(const Agent&,Vec,const std::vector<Circle>&,int ignore=-1);
Observation observe(const Agent&,const std::vector<Agent>&,const std::vector<Resource>&,const Config&);
Vec control(const Genome&,const Observation&,const RuleParams&);
double power(const Agent&,Vec,const Config&);
struct Metrics {
    unsigned active{}, supplied{}, collected{}, clusters{};
    double q{}, polarization{}, compactness{}, largest_cluster_share{}, near_rate{}, contact_rate{}, resource_fraction{},
           mean_degree{}, zero_neighbor_fraction{}, cumulative_isolation{};
};
class Simulation {
public:
    explicit Simulation(Config);
    Simulation(Config,const std::vector<Genome>&);
    Simulation(Config,std::vector<Agent>,std::vector<Resource>);
    void step();
    Metrics metrics() const;
    const std::vector<Agent>& agents() const {return agents_;}
    const std::vector<Resource>& resources() const {return resources_;}
    unsigned tick() const {return tick_;}
    std::uint64_t active_agent_steps() const {return active_steps_;}
private:
    Config c_;
    std::vector<Agent> agents_;
    std::vector<Resource> resources_;
    std::vector<unsigned> degree_;
    std::mt19937_64 rng_;
    std::normal_distribution<double> normal_{0,1};
    unsigned tick_{};
    std::uint64_t close_pairs_{}, contact_entries_{}, pair_opportunities_{}, isolated_steps_{}, active_steps_{};
    void update_degrees();
};
}

