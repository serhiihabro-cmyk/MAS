#pragma once
#include "mas/model.hpp"

namespace mas::evo {
using Genes=std::array<double,10>;
using Population=std::vector<Genes>;
enum class Mode { A, B, C, D };
struct Params {
    double beta_energy{.25},beta_contact{.10};
    double q_ref{5},energy_ref{100},contact_ref{5};
    double initial_sd{.10}, mutation_sd{.05}, mutation_probability{.10}, crossover_probability{.80}, elite_fraction{.05};
    unsigned tournament{3};
    void validate() const;
};
struct Outcome {
    double collected{}, spent{}, contacts{};
    Outcome& operator+=(Outcome a) {collected+=a.collected;spent+=a.spent;contacts+=a.contacts;return *this;}
    Outcome operator/(double n) const {return {collected/n,spent/n,contacts/n};}
};
struct Evaluation {std::vector<Outcome> individual;Metrics group;double min_energy{};std::uint64_t active_steps{};};

Genome decode(const Genes&);
Genes encode(const Genome&);
bool enabled(Mode,std::size_t gene);
std::uint64_t derive(std::uint64_t block,std::uint64_t role,std::uint64_t index);
double fitness(Outcome,const Params&);
Population initialize(const Genes&,unsigned n,Mode,const Params&,std::uint64_t seed);
Population reproduce(const Population&,const std::vector<double>&,const Genes&,Mode,const Params&,std::uint64_t seed);
Evaluation evaluate(Config,const Population&,std::uint64_t environment_seed);
}
