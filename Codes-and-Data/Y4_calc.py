'''
Y4_calc.py: helium-4 mass fraction Y4 on a grid of v/v0 and md - mu.

Runs BBN_evolution once for every grid point, several at a time (one per CPU core), and saves
the grid to digitized-plots/Weak-scale-BBN-plots/Y4_contour_data_NxN.npz for the contour plot.
Set the size of the grid with points_per_axis below.

How to run it (from inside the Codes-and-Data folder, because the save path starts there):
    python Y4_calc.py
'''

import numpy as np
import warnings                           # to silence harmless overflow warnings
import concurrent.futures                 # to run several grid points at the same time
from tqdm import tqdm                     # progress bar

import bbn_core as bbn

## Grid size ##
# Number of points for v/v0 and for md - mu (100 gives a 100 x 100 grid, about 4 hours on 4 cores).
# Same grid size runs get overwritten in the output file
points_per_axis = 100

## Constants ##
m_u_0 = 2.16 # Real-world up quark mass [MeV]
m_d_0 = 4.7 # Real-world down quark mass [MeV]
m_p_0 = 938.272 # Real-world proton mass [MeV]
m_n_0 = 939.565 # Real-world neutron mass [MeV]
m_e_0 = 0.511 # Real-world electron mass [MeV]
m_pi0_0 = 134.977 # Real-world neutral pion (pi^0) mass [MeV]
B_A_O16 = 7.976 # Binding energy per nucleon of oxygen-16 [MeV]
delta_iso = 2.39 # Part of mn - mp that comes from md - mu, in the real world [MeV]
delta_iso_err = 0.21 # Uncertainty in delta_iso [MeV]
delta_EM = (m_n_0 - m_p_0) - delta_iso # Part of mn - mp that comes from electric charge (negative) [MeV]


def m_n_minus_m_p(m_d_minus_m_u):
    '''
    Neutron - proton mass difference for a given down - up quark mass difference.
    The quark-mass part scales with md - mu; the electric-charge part stays fixed.

    INPUT :
    m_d_minus_m_u : md - mu in [MeV] (number or ndarray)

    OUTPUT :
    mn - mp in [MeV] (same shape as the input)
    '''
    return delta_iso * m_d_minus_m_u / (m_d_0 - m_u_0) + delta_EM


def compute_Y4(args):
    '''
    Final Y4 for one grid point. Each worker process has its own copy of bbn_core, so changing
    its constants here does not affect the other processes.

    INPUT :
    args : (v_ratio_val, mass_split_val, T_array), where
           v_ratio_val    : v/v0 [unitless]
           mass_split_val : mn - mp in [MeV]
           T_array        : photon temperatures in [MeV], from high to low

    OUTPUT :
    Y4 : final helium-4 mass fraction [unitless]
    '''
    v_ratio_val, mass_split_val, T_array = args

    # Set v and Q for this grid point (all other constants keep their original values)
    bbn.set_params(v = v_ratio_val * bbn.v0, Q = mass_split_val)

    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', category=RuntimeWarning)
        Y = bbn.BBN_evolution(T_array)

    # Row 5 is helium-4, [-1] is the last time, and 4 is its mass number
    return 4 * Y.y[5][-1]


# The worker processes may import this file too. This line makes sure that only the main
# program, and not each worker, builds the grid and starts the calculation.
if __name__ == '__main__':

    # Photon temperatures, from high to low (the same for every grid point)
    Ti = 1e1   # MeV
    Tf = 1e-3  # MeV
    n = 1024
    T = np.geomspace(Ti, Tf, n)

    # Grid: row i has v_ratio[i], column j has md_minus_mu[j]
    v_ratio = np.geomspace(0.1, 20, points_per_axis)
    md_minus_mu = np.geomspace(2.04, 7, points_per_axis) # [MeV]

    v_ratio_grid, md_minus_mu_grid = np.meshgrid(v_ratio, md_minus_mu, indexing='ij')
    mass_splits = m_n_minus_m_p(md_minus_mu_grid)

    # List of tasks, one per grid point, going through the grid row by row
    tasks = []
    rows, cols = mass_splits.shape
    for i in range(rows):
        for j in range(cols):
            tasks.append((v_ratio_grid[i, j], mass_splits[i, j], T))

    print(f"Distributing {len(tasks)} tasks across all CPU cores...")

    # Run the tasks in parallel. executor.map gives the results in the same order as the tasks.
    with concurrent.futures.ProcessPoolExecutor() as executor:
        flat_results = list(tqdm(executor.map(compute_Y4, tasks), total=len(tasks), desc="Calculating Y4 Grid"))

    # Fold the list of results back into the shape of the grid
    Y4_values = np.array(flat_results).reshape(rows, cols)

    # Save the grids to a compressed .npz file
    output_filename = f"digitized-plots/Weak-scale-BBN-plots/Y4_contour_data_{points_per_axis}x{points_per_axis}.npz"
    np.savez_compressed(output_filename,
                        v_ratio=v_ratio_grid,
                        md_minus_mu=md_minus_mu_grid,
                        Y4=Y4_values)

    print(f"Computation complete. Data saved to {output_filename}")