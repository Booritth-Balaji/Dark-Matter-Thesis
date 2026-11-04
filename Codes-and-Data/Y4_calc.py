import numpy as np 
from scipy.special import *
from scipy.optimize import *
from scipy import interpolate
from scipy.integrate import *
from matplotlib import pyplot as plt
from matplotlib.ticker import LogFormatterSciNotation, LogLocator
import pandas as pd
import warnings
import os
import concurrent.futures
from tqdm import tqdm

import bbn_core as bbn

# Setting up constants 
m_u_0 = 2.16  # MeV
m_d_0 = 4.7  # MeV
m_p_0 = 938.272  # MeV
m_n_0 = 939.565  # MeV
m_e_0 = 0.511    # MeV 
m_pi0_0 = 134.977  # pi^0 mass in MeV
B_A_O16 = 7.976  # MeV
delta_iso = 2.39  # MeV
delta_iso_err = 0.21  # MeV
delta_EM = (m_n_0 - m_p_0) - delta_iso  # MeV

def m_n_minus_m_p(m_d_minus_m_u):
    return delta_iso * m_d_minus_m_u / (m_d_0 - m_u_0) + delta_EM

# 1. Create a top-level worker function to handle a single grid point
def compute_Y4(args):
    v_ratio_val, mass_split_val, T_array = args
    
    # Modify the module state locally within this specific process
    bbn.v = v_ratio_val * bbn.v0
    bbn.Q = mass_split_val
    
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', category=RuntimeWarning)
        Y = bbn.BBN_evolution(T_array)
        
    return (Y.y[5][-1]) * 4

# 2. Protect the entry point
if __name__ == '__main__':
    Ti = 1e1   # MeV 
    Tf = 1e-3  # MeV
    n =  1024
    T = np.geomspace(Ti, Tf, n)

    v_ratio = np.geomspace(0.1, 20, 100)
    md_minus_mu = np.geomspace(2.04, 7, 100)

    v_ratio_grid, md_minus_mu_grid = np.meshgrid(v_ratio, md_minus_mu, indexing='ij')
    mass_splits = m_n_minus_m_p(md_minus_mu_grid)

    # 3. Package the grid variables into a flat list of tuples for the executor
    tasks = []
    rows, cols = mass_splits.shape
    for i in range(rows):
        for j in range(cols):
            tasks.append((v_ratio_grid[i, j], mass_splits[i, j], T))

    print(f"Distributing {len(tasks)} tasks across all CPU cores...")
    
    # 4. Run the process pool with the progress bar
    with concurrent.futures.ProcessPoolExecutor() as executor:
        flat_results = list(tqdm(executor.map(compute_Y4, tasks), total=len(tasks), desc="Calculating Y4 Grid"))

    # 5. Reshape the 1D results array back into your original 100x100 grid layout
    Y4_values = np.array(flat_results).reshape(rows, cols)
    
    # 6. Save the arrays to a compressed .npz file
    output_filename = 'digitized-plots/Weak-scale-BBN-plots/Y4_contour_data.npz'
    np.savez_compressed(output_filename, 
                        v_ratio=v_ratio_grid, 
                        md_minus_mu=md_minus_mu_grid, 
                        Y4=Y4_values)
    
    print(f"Computation complete. Data saved to {output_filename}")