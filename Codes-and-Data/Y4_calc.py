'''
Y4_calc.py: finds the helium-4 mass fraction Y4 on a grid of v/v0 and md - mu,
and saves it for the contour plot.

Run it from inside the Codes-and-Data folder, so the save path works:
    python Y4_calc.py
'''

import numpy as np
import warnings                           # to hide warnings from the BBN solver
import concurrent.futures                 # to run several grid points at the same time
from tqdm import tqdm                     # progress bar

import bbn_core as bbn

# Number of grid points along each axis (100 gives a 100 x 100 grid, about 4 hours on 4 cores).
# A new run with the same grid size overwrites the old output file.
points_per_axis = 100

# Real-world constants
m_u_0 = 2.16       # up quark mass [MeV], MS-bar at 2 GeV, PDG 2024
m_d_0 = 4.7        # down quark mass [MeV], MS-bar at 2 GeV, PDG 2024
m_p_0 = 938.272    # proton mass [MeV], PDG 2024
m_n_0 = 939.565    # neutron mass [MeV], PDG 2024
m_e_0 = 0.511      # electron mass [MeV], PDG 2024
m_pi0_0 = 134.977  # neutral pion mass [MeV], PDG 2024
B_A_O16 = 7.976    # binding energy per nucleon of oxygen-16 [MeV], AME 2020
delta_iso = 2.39   # part of mn - mp from md - mu [MeV], lattice value quoted in Hall et al. 2014, below Eq. 6
delta_iso_err = 0.21  # uncertainty in delta_iso [MeV], same source

# Part of mn - mp from electric charge (negative) [MeV]
delta_EM = (m_n_0 - m_p_0) - delta_iso


def m_n_minus_m_p(m_d_minus_m_u):
    '''
    Finds mn - mp for a given md - mu.

    INPUT :
    m_d_minus_m_u : md - mu [MeV]

    OUTPUT :
    mn - mp [MeV]
    '''
    # The quark-mass part scales with md - mu; the electric-charge part stays fixed (Eq. 6, Hall et al. 2014)
    return delta_iso * m_d_minus_m_u / (m_d_0 - m_u_0) + delta_EM


def compute_Y4(args):
    '''
    Runs BBN for one grid point and returns the final Y4.

    INPUT :
    args : (v_ratio_val, mass_split_val, T_array)
           v_ratio_val    : v/v0
           mass_split_val : mn - mp [MeV]
           T_array        : photon temperatures, from high to low [MeV]

    OUTPUT :
    Y4 : final helium-4 mass fraction
    '''
    v_ratio_val, mass_split_val, T_array = args

    # Set v and Q for this grid point. set_params resets all other constants, and each
    # worker process has its own copy of bbn_core, so grid points don't affect each other.
    bbn.set_params(v = v_ratio_val * bbn.v0, Q = mass_split_val)

    # Run BBN, hiding RuntimeWarnings (e.g. overflow) from the solver
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', category=RuntimeWarning)
        Y = bbn.BBN_evolution(T_array)

    # Y4 = 4 (mass number) x helium-4 abundance (row 5) at the last time step
    return 4 * Y.y[5][-1]


# Only the main program runs this part; the worker processes skip it when they import this file
if __name__ == '__main__':

    # Photon temperatures, from high to low (the same for every grid point)
    Ti = 1e1   # start temperature [MeV]
    Tf = 1e-3  # end temperature [MeV]
    n = 1024   # number of temperature steps
    T = np.geomspace(Ti, Tf, n)

    # Grid: row i has v_ratio[i], column j has md_minus_mu[j]
    v_ratio = np.geomspace(0.1, 20, points_per_axis)
    md_minus_mu = np.geomspace(2.04, 7, points_per_axis) # [MeV]; starts at 2.04 because Y4 spikes below it (K bug)

    # 2D grids of v/v0 and md - mu, and mn - mp at every point
    v_ratio_grid, md_minus_mu_grid = np.meshgrid(v_ratio, md_minus_mu, indexing='ij')
    mass_splits = m_n_minus_m_p(md_minus_mu_grid)

    # List of tasks, one per grid point, going through the grid row by row
    tasks = []
    rows, cols = mass_splits.shape
    for i in range(rows):
        for j in range(cols):
            tasks.append((v_ratio_grid[i, j], mass_splits[i, j], T))

    print(f"Distributing {len(tasks)} tasks across all CPU cores...")

    # Run the tasks in parallel; the results come back in the same order as the tasks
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