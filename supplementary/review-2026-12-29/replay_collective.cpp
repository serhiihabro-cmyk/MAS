#include "mas/evolution.hpp"
#include <algorithm>
#include <iomanip>
#include <iostream>
#include <stdexcept>
using namespace mas;
int main(){
    Config c;
    std::cout << std::setprecision(17);
    unsigned g;
    std::uint64_t seed;
    while(std::cin >> g >> seed){
        evo::Population p(c.n);
        for(auto& genes:p) for(double& x:genes)
            if(!(std::cin>>x)) throw std::runtime_error("incomplete population");
        auto e=evo::evaluate(c,p,seed);
        auto m=e.group;
        std::cout << g << ',' << seed << ',' << m.q << ',' << m.polarization << ',' << m.clusters << ',' << m.cumulative_isolation << ','
                  << m.compactness << ',' << m.largest_cluster_share << ',' << m.mean_degree << ',' << m.zero_neighbor_fraction << '\n';
    }
}
