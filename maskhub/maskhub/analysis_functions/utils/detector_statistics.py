import numpy as np
from scipy.special import comb, factorial, stirling2
from scipy.stats import binom


def poisson_state(n, lambda_):
    """Poisson distribution for an average photon number $lambda_$."""
    return np.exp(-lambda_) * lambda_**n / factorial(n)


def p_k_counts_given_m_absorbed(k, m, nanowire_count):
    """Combinatorics of counting k photons given m absorbed.  Deals with multiple photons on single nanowire."""
    # Stirling number of the second kind: number of ways to partition n items into k non-empty subsets
    stirling_number = stirling2(m, k)

    # Binomial coefficient: number of ways to choose k wires from nanowire_count wires
    binom_coeff = comb(nanowire_count, k, exact=False)

    # Number of favorable outcomes
    favorable = stirling_number * binom_coeff * factorial(k)

    # Total number of outcomes: each photon can go into any of nanowire_count wires
    total = nanowire_count ** np.float64(m)

    return favorable / total


def poisson_state_matrix(lambda_, max_incident=50):
    x_lambda, x_n = np.meshgrid(lambda_, np.arange(max_incident + 1))
    return poisson_state(x_n, x_lambda)


def counting_matrix(nanowire_count=100, max_absorbed=50, max_count=50):
    m_absorbed, k_counts = np.meshgrid(np.arange(max_absorbed + 1), np.arange(max_count + 1))
    return p_k_counts_given_m_absorbed(k_counts, m_absorbed, nanowire_count)


def binomial_matrix(absorption_probability=0.9, max_incident=50, max_absorbed=50):
    n_incident, m_absorbed = np.meshgrid(np.arange(max_incident + 1), np.arange(max_absorbed + 1))
    return binom.pmf(m_absorbed, n_incident, absorption_probability)


def one_plus_count_vector(n=50):
    vec = np.ones(n + 1)
    vec[0] = 0
    return vec
