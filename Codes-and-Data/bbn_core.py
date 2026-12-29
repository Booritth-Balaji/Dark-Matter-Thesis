'''
bbn_core.py: Big Bang Nucleosynthesis (BBN) where the Higgs VEV v and mn - mp (Q) can be changed.
Adapted from BBN-simple (Meador-Woodruff & Huterer 2024), with updated REACLIB rates.

How to use it:
    import bbn_core as bbn
    bbn.set_params(v=2*bbn.v0, Q=1.1)   # optional: change constants by name
    Y = bbn.BBN_evolution(T)            # T: photon temperatures [MeV], from high to low
    Y4 = 4 * Y.y[5][-1]                 # final helium-4 mass fraction

Units: MeV, with hbar = c = kB = 1, unless a comment says otherwise.
'''

# ===================================================================================== #
### IMPORT STATEMENTS ###
# ===================================================================================== #

import numpy as np
from scipy import interpolate                         # to turn arrays into functions of time
from scipy.integrate import solve_ivp, quad           # ODE solver; numerical integration (for K)
from scipy.special import zeta, roots_laguerre        # Riemann zeta (for NSE); Gauss-Laguerre quadrature points

# ===================================================================================== #
### CONSTANTS ###
# ===================================================================================== #

# Numbers
pi = np.pi
zeta_3 = zeta(3)  # Riemann zeta(3), used in the photon number density

# Masses [MeV], from BBN-simple
me0 = 0.510998       # electron
mp = 938.272013     # proton
mn = 939.565346     # neutron
md = 1875.612793    # deuterium
mt = 2808.920906    # tritium
m3 = 2808.391383    # helium-3
m4 = 3727.379109    # helium-4
mli6 = 5603.05141   # lithium-6
mli7 = 6533.833166  # lithium-7
mbe7 = 6534.184060  # beryllium-7
amu = 931.494003    # atomic mass unit

me = me0  # electron mass used in the calculation [MeV]; change it to vary me

Q0 = mn - mp  # real-world mn - mp [MeV], never changed
Q = Q0        # mn - mp used in the calculation [MeV]; change it to vary mn - mp

q0 = Q0/me  # real-world mn - mp in units of me, never changed

# Binding energies [MeV], from BBN-simple
Bd = 2.224    # deuterium
Bt = 8.50     # tritium
B3 = 7.718    # helium-3
B4 = 28.295   # helium-4
Bli7 = 39.2   # lithium-7
Bbe7 = 37.6   # beryllium-7

# Physical constants
hbar = 6.582e-22      # reduced Planck constant [MeV s]
G = 6.67e-45/hbar**2  # Newton's constant [MeV^-4 s^-2]; dividing by hbar^2 makes H come out in 1/s
c = 2.99e10           # speed of light [cm/s]
kB = 8.617e-11        # Boltzmann constant [MeV/K]
NA = 6.022e23         # Avogadro's number [1/mol]
alpha =  1/137.035    # fine-structure constant from PDG 2019


# Weak-interaction constants
gA = 1.26                  # nucleon axial coupling
GF = 1.1663787e-5*1e-6     # Fermi constant [MeV^-2], PDG; the 1e-6 converts from GeV^-2
RadConst = (np.pi**2)/15   # radiation constant
taun_0 = 880               # real-world neutron lifetime [s], never changed

v0 = 246                   # real-world Higgs VEV [GeV], never changed
v = v0                     # Higgs VEV used in the calculation [GeV]; change it to vary the weak scale

# Cosmological parameters
Neff = 3.046          # effective number of neutrino species
eta0 = 6.12e-10       # baryon-to-photon ratio today

# Derived parameters (computed from other constants)

q = Q/me      # mn - mp in units of me used in the calculation; change it to vary (mn - mp)/me
h = 3.3683e4 * eta0   # baryon density constant from Kawano; gives rho_b = h * T9^3 [g/cm^3]

def f(q): 

    return quad(lambda x: (np.sqrt(x**2-1) * x * (x-q)**2 * (2 * pi * alpha))/(np.sqrt(x**2 - 1) * (1 - np.exp(-(2 * pi * alpha) / np.sqrt(x**2 - 1)))), 1, q, epsabs=1e-10, epsrel=1e-10)[0]

    # return quad(lambda x: ( x * (x-q)**2 * (2 * pi * alpha))/( (1 - np.exp(-(2 * pi * alpha) / np.sqrt(x**2 - 1)))), 1, q, epsabs=1e-10, epsrel=1e-10)[0]

    # return quad(lambda x: ( x * (x-q)**2 * np.sqrt(x**2-1)), 1, q, epsabs=1e-10, epsrel=1e-10)[0]



taun = taun_0 * (v/v0)**4 * (me0/me)**5 * (f(q0)/f(q))  # neutron lifetime [s], scaled with v, me and Q




# ===================================================================================== #
### CHANGING PARAMETERS ###
# ===================================================================================== #
# Change constants with set_params, e.g. bbn.set_params(v=2*bbn.v0, Q=1.1).
# Setting one directly (bbn.v = ...) also works, but it does not update h,
# and the next set_params call undoes it.
# globals() (used below) is the dictionary {name: value} of this file's own variables.

# Values computed from other constants; set_params can't change these directly
derived_value_names = ['h', 'q', 'taun']


def update_derived_values():
    '''
    Recomputes the values that depend on other constants (for now only h, from eta0).

    INPUTS : none
    OUTPUTS : none (changes the module's variables)
    '''
    # Add a line here (and its name to derived_value_names) for any new derived value.
    # Not recomputed on purpose: Q0 and v0 (fixed reference values), Q (set it directly;
    # changing mn does not change Q), and G, zeta_3, RadConst (fixed numbers).
    global h
    global q
    global taun
    h = 3.3683e4 * eta0 # baryon density constant, depends on eta0
    q = Q/me  # mn - mp in units of me
    taun = taun_0 * (v/v0)**4 * (me0/me)**5 * (f(q0)/f(q))  # neutron lifetime [s], scaled with v, me and Q


def numerical_constants():
    '''
    Collects every number defined at the top level of this file, with its current value.

    INPUTS : none
    OUTPUTS : dictionary {name: value}
    '''
    constants = {}
    for name, value in globals().items():
        if isinstance(value, (int, float)): # keep only numbers (skips functions, modules, lists)
            constants[name] = value
    return constants

# Original value of every constant, saved at import; set_params uses it to undo changes
default_param_values = numerical_constants()


def set_params(**changes):
    '''
    Sets constants by name, e.g. set_params(v=2*v0, Q=1.1). Every constant not given goes
    back to its original value, so set_params() with nothing given restores them all.

    INPUTS :
    **changes : name=value pairs (Python collects them into a dictionary {name: value})

    OUTPUTS : none (changes the module's variables)
    '''
    # Check all names first, so nothing changes if one is wrong (a typo, or a derived value like h)
    for name in changes:
        if name not in default_param_values:
            raise ValueError(f"'{name}' is not a constant in bbn_core. Check the spelling.")
        if name in derived_value_names:
            raise ValueError(f"'{name}' is computed from other constants; change those instead.")

    # Reset all constants to their original values first
    for name, value in default_param_values.items():
        globals()[name] = value

    # Then set the new values, and recompute the values that depend on them
    for name, value in changes.items():
        globals()[name] = value
    update_derived_values()


# ===================================================================================== #
### USEFUL CONVERSIONS ###
# ===================================================================================== #

def K9toMeV(T):
    '''
    Converts a temperature from 10^9 K (T9) to MeV.

    INPUT :
    T : temperature [10^9 K]

    OUTPUT :
    temperature [MeV]
    '''
    K = 8.619e-5  # 1 K in eV (Meador-Woodruff & Huterer 2024, below Eq. 6)
    K9 = K*1e9    # 10^9 K in eV
    MeV = K9/1e6  # 10^9 K in MeV
    return MeV*T

def MeVtoK9(T):
    '''
    Converts a temperature from MeV to 10^9 K (T9).

    INPUT :
    T : temperature [MeV]

    OUTPUT :
    temperature [10^9 K]
    '''
    eV = 1/(8.619e-5)  # 1 eV in K (Meador-Woodruff & Huterer 2024, below Eq. 6)
    MeV = eV*1e6       # 1 MeV in K
    K9 = MeV/1e9       # 1 MeV in 10^9 K
    return K9*T

def MeVtoK(T):
    '''
    Converts a temperature from MeV to Kelvin.

    INPUT :
    T : temperature [MeV]

    OUTPUT :
    temperature [K]
    '''
    eV = 1/(8.619e-5)  # 1 eV in K (Meador-Woodruff & Huterer 2024, below Eq. 6)
    MeV = eV*1e6       # 1 MeV in K
    return MeV*T


# ===================================================================================== #
### BACKGROUND: ENERGY DENSITIES, TEMPERATURES AND TIME ###
# ===================================================================================== #

# Gauss-Laguerre (GL) quadrature, used in ElectronPositron and WeakRate:
# roots_laguerre(N) gives points y_i and weights w_i with  integral_0^inf e^(-y) g(y) dy ≈ sum_i w_i g(y_i).
# To integrate f(y) instead, we use g = f * e^y ("reweighting").

# Eqs. 18-20, Meador-Woodruff & Huterer 2024
def ElectronPositron(T):
    '''
    Energy density, pressure and T * d(rho)/dT of the electron-positron plasma.

    INPUT :
    T : photon temperature [MeV] (number or 1D array)

    OUTPUTS :
    rhoe    : e+e- energy density [MeV^4]
    Pe      : e+e- pressure [MeV^4]
    drhoedT : T * d(rhoe)/dT [MeV^4]
    '''

    # GL quadrature points (y) and weights, and the scaled electron mass x = me/T
    N = 64
    points, weights = roots_laguerre(N)
    y = points
    x = np.expand_dims(me/T,-1)
    dist = np.sqrt(x**2 + y**2) # energy / T of an electron with momentum y*T

    # Energy density: integrand y^2 * E / (e^E + 1)
    rhoe_numerator = y**2 * dist

    rhoe_denominator = np.exp(dist) + 1

    # Reweight for GL quadrature, then take the weighted sum
    rhoe_integrand = rhoe_numerator/rhoe_denominator * np.exp(y)
    rhoe_integral = np.dot(rhoe_integrand, weights)

    rhoe = T**4 * (2/pi**2) * rhoe_integral

    # Pressure: integrand y^4 / (E (e^E + 1))
    Pe_numerator = y**2
    Pe_denominator = dist * (np.exp(dist) + 1)

    # Reweight and sum, as above
    Pe_integrand = y**2*Pe_numerator/Pe_denominator * np.exp(y)
    Pe_integral = np.dot(Pe_integrand, weights)

    Pe = T**4 * (2/(3 * pi**2)) * Pe_integral

    # T * d(rhoe)/dT, used in Friedmann for dTnu/dT and dt/dT
    drhoedT_integrand = y**2 * dist**2  * np.exp(dist) /(rhoe_denominator) * np.exp(y)/(rhoe_denominator)
    drhoedT_integral = np.dot(drhoedT_integrand,weights)
    drhoedT = T**4 * (2/pi**2) * drhoedT_integral

    return rhoe, Pe, drhoedT

# Eqs. 11-12, Meador-Woodruff & Huterer 2024
def Photon(T):
    '''
    Photon energy density and pressure at temperature T.

    INPUT :
    T : photon temperature [MeV] (number or 1D array)

    OUTPUTS :
    rhogamma : photon energy density [MeV^4]
    Pgamma   : photon pressure [MeV^4]
    '''

    rhogamma = pi**2/15 * T**4
    Pgamma = rhogamma/3

    return rhogamma, Pgamma

# Eq. 13, Meador-Woodruff & Huterer 2024
def Neutrino(Tnu):
    '''
    Energy density and pressure of Neff species of massless neutrinos and antineutrinos.

    INPUT :
    Tnu : neutrino temperature [MeV]

    OUTPUTS :
    rhoneutrino : neutrino energy density [MeV^4]
    Pneutrino   : neutrino pressure [MeV^4]
    '''
    # The 7/8 is because neutrinos are fermions
    rhoneutrino =7/8*pi**2/15 *Neff* Tnu**4
    Pneutrino = rhoneutrino/3

    return rhoneutrino, Pneutrino

def Friedmann(T, state):
    '''
    Right-hand side of the background equations: how Tnu and t change with the photon temperature T.

    INPUTS :
    T     : photon temperature [MeV]
    state : [Tnu, t], the neutrino temperature [MeV] and the time [s] at this T

    OUTPUTS :
    [dTnu/dT, dt/dT]
    '''
    Tnu = state[0]

    # Energy densities and pressures of each component at this temperature
    rhog, Pg = Photon(T)
    rhonu,Pnu = Neutrino(Tnu)
    rhoe, Pe,cve = ElectronPositron(T)

    # d(rho)/dT of the photon + e+e- plasma (photons: d(rho)/dT = 4 rho / T)
    drhodT = (cve+4*rhog)/T

    # Hubble rate [1/s] from the Friedmann equation, H^2 = (8 pi G / 3) * rho_total
    # (Eq. 1, Meador-Woodruff & Huterer 2024)
    H = np.sqrt(rhoe + rhonu + rhog) * np.sqrt(8*pi*G/3)

    # Continuity equation for the photon + e+e- plasma; neutrinos are decoupled (Eq. 3, same paper)
    drhodt = -3*H*(rhoe +rhog + Pe + Pg)

    # Chain rule: dt/dT = (drho/dT) / (drho/dt)
    dtdT = drhodT/drhodt

    # Decoupled neutrinos just redshift, Tnu ∝ 1/a, so dTnu/dt = -H Tnu
    dTnudT = -H*Tnu*dtdT

    return [dTnudT,dtdT]


# ===================================================================================== #
### WEAK RATES AND THE NEUTRON/PROTON EVOLUTION ###
# ===================================================================================== #

# Eqs. 27-29, Meador-Woodruff & Huterer 2024
def WeakRate(T,Tnu):
    '''
    Weak n -> p and p -> n conversion rates. Uses the module values of v and Q.

    INPUTS :
    T   : photon temperature [MeV] (1D array)
    Tnu : neutrino temperature [MeV] (1D array)

    OUTPUTS :
    lnp : n -> p rate [1/s]
    lpn : p -> n rate [1/s]
    '''

    # Normalization K, set so that the free-neutron decay rate is 1/taun:
    K = 1/(quad(lambda x: np.sqrt(x**2-1)*x*(q-x)**2, 1, q, epsabs=1e-10, epsrel=1e-10)[0])* (1/taun)

    # GL quadrature points and weights
    N = 64
    points, weights = roots_laguerre(N)

    # Shorthands: x = electron energy / me, z = me/T, znu = me/Tnu
    z = np.expand_dims(me/(T),-1)
    x = points + 1 # shift the points from [0, inf) to [1, inf)
    znu = np.expand_dims(me/(Tnu), -1)

    # p -> n integrand (Eq. 28)
    int1 = (x*(x+q)**2 * (x**2 - 1)**(1/2))
    denom1 = ((1+np.exp(-x*z))*(1+np.exp((x+q)*znu)))
    int2 = (x*(x-q)**2 * (x**2 - 1)**(1/2))
    denom2 = ((1+np.exp(x*z))*(1+np.exp(-(x-q)*znu)))

    lpn = K*(int1/denom1+int2/denom2)

    # n -> p integrand: the same with q -> -q (Eq. 29)
    rint1 = (x*(x-q)**2 * (x**2 - 1)**(1/2))
    rdenom1 = ((1+np.exp(-x*z))*(1+np.exp((x-q)*znu)))

    rint2 = (x*(x+q)**2 * (x**2 - 1)**(1/2))
    rdenom2 =((1+np.exp(x*z))*(1+np.exp((-(x+q))*znu)))

    lnp = K*(rint1/rdenom1 + rint2/rdenom2)

    # Reweight for GL quadrature (with x = y + 1, e^y becomes e^(x-1))
    lnp = lnp*np.exp(x-1)
    lpn = lpn*np.exp(x-1)

    # Integrals as weighted sums
    lnp = np.dot(lnp, weights)
    lpn = np.dot(lpn,weights)

    return lnp, lpn


def n_p_abundance(T, state):
    '''
    Right-hand side of the n/p equations: how t, Tnu, X_n and X_p change with the photon
    temperature T, with only the weak n <-> p reactions.

    INPUTS :
    T     : photon temperature [MeV]
    state : [t, Tnu, X_n, X_p]: time [s], neutrino temperature [MeV], neutron and proton fractions

    OUTPUTS :
    [dt/dT, dTnu/dT, dX_n/dT, dX_p/dT]
    '''

    t, Tnu, X_n, X_p = state

    # Weak conversion rates at this temperature [1/s]
    lambda_n2p, lambda_p2n = WeakRate(T, Tnu)

    # Background evolution: how t and Tnu change with T
    dTnu_dT, dt_dT = Friedmann(T, [Tnu, t])

    # Gain minus loss for neutrons and protons (Eq. 30, Meador-Woodruff & Huterer 2024),
    # times dt/dT to turn d/dt into d/dT
    dXn_dT = ( lambda_p2n * X_p - lambda_n2p * X_n ) * dt_dT

    dXp_dT = ( lambda_n2p * X_n - lambda_p2n * X_p ) * dt_dT

    return [dt_dT, dTnu_dT, dXn_dT, dXp_dT]


def np_evolution(T):
    '''
    Finds t, Tnu and the neutron and proton fractions at each photon temperature in T,
    with only the weak n <-> p reactions. Uses the module values of v and Q.

    INPUT :
    T : photon temperatures [MeV], from high to low

    OUTPUTS (arrays over T) :
    t   : time [s]
    Tnu : neutrino temperature [MeV]
    X_n : neutron fraction
    X_p : proton fraction
    '''

    Ti = T[0]

    # Step 1: solve the background for t and Tnu as functions of T
    FriedmannIntegration= solve_ivp(Friedmann,T[[0,-1]],[Ti,0], t_eval=T)
    T = FriedmannIntegration.t
    Tnu = FriedmannIntegration.y[0]
    t = FriedmannIntegration.y[1]

    # Time as a function of T, used for neutron decay below
    t_as_func_of_T = interpolate.interp1d(T, t, kind='linear', fill_value='extrapolate')


    # Step 2: initial abundances of n and p (freeze-out formula, including neutron decay)
    def n_p_initial_abundance(Temp):
        '''
        Neutron and proton fractions from freeze-out, including neutron decay up to the time at Temp.

        INPUT :
        Temp : photon temperature [MeV]

        OUTPUTS :
        X_n, X_p : neutron and proton fractions
        '''

        T_fo = 0.9 * (v/v0)**(4/3) # freeze-out temperature [MeV]
        Gamma_n = 1/taun # neutron decay rate [1/s]

        exp_factor = (Q/T_fo) + Gamma_n * t_as_func_of_T(Temp)

        X_n = 1/(1 + np.exp(exp_factor))
        X_p = 1 - X_n

        return X_n, X_p


    Xn_initial = n_p_initial_abundance(Ti)[0]
    Xp_initial = n_p_initial_abundance(Ti)[1]

    # Step 3: solve for t, Tnu and the abundances of n and p as functions of T
    abundance = solve_ivp(fun= n_p_abundance, t_span= T[[0, -1]], y0= [0, Ti, Xn_initial, Xp_initial], t_eval= T, method= 'Radau')

    t = abundance.y[0]
    Tnu = abundance.y[1]
    X_n = abundance.y[2]
    X_p = abundance.y[3]

    return t, Tnu, X_n, X_p


# ===================================================================================== #
### STRONG (NUCLEAR) REACTION RATES ###
# ===================================================================================== #

def StrongRates(T9, Tnu9):
    """
    Forward and reverse rates of the 11 nuclear reactions, from REACLIB fits.

    INPUTS :
    T9   : photon temperature [10^9 K] (number or array)
    Tnu9 : neutrino temperature [10^9 K] (not used; kept so existing calls still work)

    OUTPUTS :
    [ForwardRate, ReverseRate] : each an [11 x n] array, one row per reaction (in the order
                                 below), already multiplied by the baryon density
    """

    # Written out one reaction at a time, to show the network clearly

    # Baryon mass density, rho_b = h * T9^3  [g/cm^3]
    rhob = h*(T9)**3

    T9 = np.asarray(T9)

    # Temperature terms used by every fit, computed once.
    # T9 is clipped to [1e-3, 10] because the fits blow up for T9 above ~10.
    T9_fit = np.clip(T9, 1e-3, 10)
    T913_fit = T9_fit**(1/3)
    T953_fit = T9_fit**(5/3)
    logT9_fit = np.log(T9_fit)

    def fit(a0, a1, a2, a3, a4, a5, a6):
        '''
        One REACLIB fit term (some reactions add up several):
            exp(a0 + a1/T9 + a2/T9^(1/3) + a3*T9^(1/3) + a4*T9 + a5*T9^(5/3) + a6*ln(T9))

        INPUTS :
        a0 ... a6 : fit coefficients

        OUTPUT :
        value of the term at the clipped T9 (same shape as T9)
        '''
        return np.exp(a0 + a1/T9_fit + a2/T913_fit + a3*T913_fit
                    + a4*T9_fit + a5*T953_fit + a6*logT9_fit)

    # Thermal cross-sections NA <sigma v> [cm^3 / (s mol)], REACLIB fits (Cyburt et al. 2010)

    crosssection = np.asarray([

        #1. p + n --> D + γ
        fit(8.846880e+00, 0.000000e+00, 0.000000e+00, -1.020820e-02, -8.939590e-02, 6.967040e-03, 1.000000e+00) + fit(1.236870e+01, 0.000000e+00, 0.000000e+00, -2.706180e+00, 1.171800e-01, -3.127880e-03, 4.691270e-01) + fit(1.075480e+01, 0.000000e+00, 0.000000e+00, -2.304720e+00, -8.878620e-01, 1.376630e-01, 0.000000e+00),

        #2. D + p --> He3 + γ
        fit(6.732230e+00, -4.379150e-04, -3.583620e+00, 2.882830e+00, -1.186750e-01, -4.208940e-16, -6.131680e-01),

        #3. D + D --> n + He3
        fit(1.908760e+01,-1.900200e-04,-4.229200e+00,1.693200e+00,-8.555290e-02,-1.357090e-25,-7.345130e-01),

        #4. D + D --> p + T
        fit(1.880520e+01,4.362090e-05,-4.322960e+00,1.915720e+00,-8.156200e-02,-3.288040e-22,-8.795180e-01),

        #5. He3 + n --> p + T
        fit(2.037870e+01,0.000000e+00,0.000000e+00,-3.327880e-01,-7.004850e-01,9.765210e-02,0.000000e+00) + fit(1.927620e+01,0.000000e+00,0.000000e+00,4.385570e-02,-2.015270e-01,1.534330e-02,1.000000e+00),

        #6. T + D --> n + He4
        fit(3.934570e+01, 0.000000e+00, -4.524400e+00, -1.640280e+01, 1.731030e+00, -1.229660e-01, 2.313040e+00) + fit(2.517940e+01, 0.000000e+00, -4.524400e+00, 3.503370e-01, 5.874700e-01, -8.849090e+00, -6.666670e-01),

        #7. He3 + D --> p + He4
        fit(2.468390e+01, 0.000000e+00, -7.182000e+00, 4.732880e-01, 1.468470e+00, -2.796030e+01, -6.666670e-01) + fit(4.129690e+01, 0.000000e+00, -7.182000e+00, -1.713490e+01, 1.369080e+00, -8.144230e-02, 3.353950e+00),

        #8. He3 + He4 --> Be7 + γ
        fit(1.560990e+01, 0.000000e+00, -1.282710e+01, -3.082250e-02, -6.546850e-01, 8.963310e-02, -6.666670e-01) + fit(1.770750e+01, 0.000000e+00, -1.282710e+01, -3.812600e+00, 9.422850e-02, -3.010180e-03, 1.333330e+00),

        #9. T + He4 --> Li7 + γ
        fit(1.361620e+01,0.000000e+00,-8.080500e+00,-2.175140e-01,-1.148590e-01,4.700430e-02,-6.666670e-01),

        #10. Be7 + n --> p + Li7
        fit(2.178990e+01,7.280980e-04,-3.025400e-01,-3.602000e-01,1.747200e-01,-2.230000e-02,-4.581000e-01),

        #11. Li7 + p --> He4 + He4
        fit(2.044380e+01,0.000000e+00,-8.472700e+00,2.979340e-01,5.823350e-02,-4.133830e-03,-6.666670e-01) + fit(2.189990e+01,-2.615270e+01,0.000000e+00,0.000000e+00,0.000000e+00,0.000000e+00,-1.500000e+00) + fit(1.195760e+01,0.000000e+00,-8.472700e+00,4.179430e-01,5.345650e+00,-4.868400e+00,-6.666670e-01) + fit(1.425380e+01,-4.478000e+00,0.000000e+00,0.000000e+00,0.000000e+00,0.000000e+00,-1.500000e+00)
        ])

    # Forward rates = cross-section * baryon density (Eq. 40, Meador-Woodruff & Huterer 2024)
    ForwardRate = (crosssection)*rhob

    # Energy released (Q-value) of each reaction in MeV, converted to T9 units
    mass_excess = MeVtoK9(np.array([
        2.22457,5.493, 3.2689 ,4.03266,0.7638, 17.589 , 18.353, 1.5861,2.467, 1.644, 17.347
        ]))

    # Masses of the particles in atomic mass units
    an, ap, ad, at, a3, a4, ali7, abe7 = np.array([mn, mp, md, mt, m3, m4, mli7, mbe7])/amu

    # Reverse-rate prefactors from detailed balance (reverse = prefactor * forward)
    conversion = 0.98677e10 # extra factor for reactions that emit a photon (Eq. 42)
    prefactors = np.array([

        # Each line: ratio of spin factors g x (mass ratio)^(3/2) x exp(-Q/T9)
        # g = 2 for n, p, T, He3; 3 for D; 1 for He4; 4 for Li7 and Be7

        #1. p + n --> D + γ
        conversion*((2*2)/(3) * ((an*ap)/(ad))**(3/2)* rhob**(-1) * T9**(3/2) * np.exp(-mass_excess[0]/(T9))),
        #2. D + p --> He3 + γ
        conversion*((3*2)/(2) * ((ad*ap)/(a3))**(3/2)* rhob**(-1) * T9**(3/2)* np.exp(-mass_excess[1]/(T9))),
        #3. D + D --> n + He3
        (3*3)/(2*2) * ((ad*ad)/(an*a3))**(3/2)* np.exp(-mass_excess[2]/(T9)),
        #4. D + D --> p + T
        (3*3)/(2*2) * ((ad*ad)/(ap*at))**(3/2)* np.exp(-mass_excess[3]/(T9)),
        #5. He3 + n --> p + T
        (2*2)/(2*2) * ((a3*an)/(ap*at))**(3/2)* np.exp(-mass_excess[4] /(T9)),
        #6. T + D --> n + He4
        (2*3)/(2*1) * ((at*ad)/(an*a4))**(3/2)* np.exp(-mass_excess[5]/(T9)),
        #7. He3 + D --> p + He4
        (2*3)/(2*1) * ((a3*ad)/(ap*a4))**(3/2)* np.exp(-mass_excess[6]/(T9)),
        #8. He3 + He4 --> Be7 + γ
        conversion*((2*1)/(4) * ((a3*a4)/(abe7))**(3/2)* rhob**(-1) * T9**(3/2)* np.exp(-mass_excess[7]/(T9))),
        #9. T + He4 --> Li7 + γ
        conversion*((2*1)/(4) * ((at*a4)/(ali7))**(3/2)* rhob**(-1) * T9**(3/2)* np.exp(-mass_excess[8]/(T9))),
        #10. Be7 + n --> p + Li7
        (2*4)/(2*4) * ((an*abe7)/(ap*ali7))**(3/2)* np.exp(-mass_excess[9]/(T9)),
        #11. Li7 + p --> He4 + He4
        (4*1)/(1*1) * ((ali7*ap)/(a4*a4))**(3/2)* np.exp(-mass_excess[10]/(T9))
        ])

    # Reverse rates (Eqs. 41-42, Meador-Woodruff & Huterer 2024)
    ReverseRate = prefactors*ForwardRate

    return np.asarray([ForwardRate, ReverseRate])


# ===================================================================================== #
### FULL BBN EVOLUTION (THE NUCLEAR NETWORK) ###
# ===================================================================================== #

def BBN_evolution(T):
    '''
    Runs the full BBN calculation and returns the abundances over time.
    Uses the module values of v and Q.

    INPUT :
    T : photon temperatures [MeV], from high to low (e.g. np.geomspace(10, 1e-3, 1024))

    OUTPUT :
    Y : solve_ivp result. Y.t is time [s]; Y.y[i] is the abundance of species i over time,
        in the order (p, n, D, T, He3, He4, Be7, Li7). Mass fraction = mass number x abundance.
    '''

    # Background (t, Tnu) and n/p fractions over T
    t, Tnu, X_n, X_p = np_evolution(T)

    # Temperatures in units of 10^9 K, as used by the REACLIB rates
    T9i = MeVtoK9(T[0])
    T9 = MeVtoK9(T)
    Tnu9 = MeVtoK9(Tnu)

    # Nuclear statistical equilibrium (NSE)
    def NSEAbundances(T,Bind, A, g_spin):
        '''
        NSE abundance of a nucleus, without the factor Xp^Z * Xn^(A-Z) (the caller multiplies by it).

        INPUTS :
        T      : temperature [MeV]
        Bind   : binding energy [MeV]
        A      : mass number
        g_spin : spin degeneracy (2s + 1)

        OUTPUT :
        XA : NSE abundance factor
        '''
        # Eq. 23, Meador-Woodruff & Huterer 2024 (full expression in Kolb & Turner, Ch. 4)
        coeff = g_spin * eta0**(A-1) * (zeta_3**(A-1) * pow(np.pi, ((1-A)/2)) * pow(2, ((3*A-5)/2))) * A**(5/2)
        XA = coeff * (T/mn)**((3*(A-1))/2) * np.exp(Bind/T)

        return XA

    # Initial conditions for the network: n and p from np_evolution, nuclei from NSE.
    # Each nucleus gets factors Xp^Z * Xn^(A-Z) (Z protons and A-Z neutrons).

    Xn0 = X_n[0]
    Xp0 = X_p[0]

    XDNSE0 = (Xp0)**1 * (Xn0)**1 * NSEAbundances(T9i, Bd, 2, 3)
    XTNSE0 = (Xp0)**1 * (Xn0)**2 * NSEAbundances(T9i, Bt, 3, 2)
    X3NSE0 = (Xp0)**2 * (Xn0)**1 * NSEAbundances(T9i, B3, 3, 2)
    X4NSE0 = (Xp0)**2 * (Xn0)**2 * NSEAbundances(T9i, B4, 4, 1)
    XLi7NSE0 = (Xp0)**3 * (Xn0)**4 * NSEAbundances(T9i, Bli7, 7, 4)
    XBe7NSE0 = (Xp0)**4 * (Xn0)**3 * NSEAbundances(T9i, Bbe7, 7, 4)

    # Initial abundance vector for the network
    X0 = np.zeros(8,)
    X0[1] = Xn0
    X0[0] = Xp0
    X0[2] = XDNSE0
    X0[3] = XTNSE0
    X0[4] = X3NSE0
    X0[5] = X4NSE0
    X0[6] = XLi7NSE0
    X0[7] = XBe7NSE0


    # Weak and strong rates at each temperature in T
    weak_np, weak_pn = WeakRate(T, Tnu)
    ForwardRate, ReverseRate = StrongRates(T9, Tnu9)


    # The network is solved in time, so turn T9, Tnu9 and the weak rates into functions of t
    interpolation = interpolate.interp1d(t, [T9, Tnu9, weak_np, weak_pn], 'cubic',fill_value='extrapolate')


    def BBN(t,Y):
        '''
        Right-hand side of the nuclear network: the rate of change of each abundance.

        INPUTS :
        t : time [s]
        Y : abundances (Yp, Yn, YD, YT, YHe3, YHe4, YBe7, YLi7)

        OUTPUT :
        dY/dt for each abundance, in the same order
        '''

        Yp, Yn, YD, YT, YHe3, YHe4, YBe7, YLi7 = Y

        # Temperatures and weak rates (n -> p: lam_np, p -> n: lam_pn) at this time
        T9,Tnu9,lam_np,lam_pn = interpolation(t)

        # Forward (F) and reverse (R) nuclear reaction rates at this temperature
        F, R = StrongRates(T9,Tnu9)

        # Reactions (forward <--> reverse). Row F[i] is reaction number i+1 in StrongRates:
        #   F[0],  R[0]  :  1. p + n     <--> D + γ
        #   F[1],  R[1]  :  2. D + p     <--> He3 + γ
        #   F[2],  R[2]  :  3. D + D     <--> n + He3
        #   F[3],  R[3]  :  4. D + D     <--> p + T
        #   F[4],  R[4]  :  5. He3 + n   <--> p + T
        #   F[5],  R[5]  :  6. T + D     <--> n + He4
        #   F[6],  R[6]  :  7. He3 + D   <--> p + He4
        #   F[7],  R[7]  :  8. He3 + He4 <--> Be7 + γ
        #   F[8],  R[8]  :  9. T + He4   <--> Li7 + γ
        #   F[9],  R[9]  : 10. Be7 + n   <--> p + Li7
        #   F[10], R[10] : 11. Li7 + p   <--> He4 + He4

        # Contributions of the forward reactions (and the weak n <-> p conversions)
        dYpF = -lam_pn*Yp + lam_np*Yn - F[0]*Yp*Yn - F[1]*Yp*YD + (1/2)*F[3]*YD**2 + F[4]*YHe3*Yn + F[6]*YHe3*YD + F[9]*YBe7*Yn - F[10]*YLi7*Yp
        dYnF = -lam_np*Yn + lam_pn*Yp - F[0]*Yp*Yn +  (1/2) * F[2]*YD**2 - F[4]*YHe3*Yn + F[5]*YT*YD - F[9]*YBe7*Yn
        dYDF = F[0]*Yp*Yn - F[1]*Yp*YD - F[2]*YD**2 - F[3]*YD**2 - F[5]*YT*YD - F[6]*YHe3*YD
        dYTF = (1/2)* F[3]*YD**2 + F[4]*YHe3*Yn - F[5]*YT*YD - F[8]*YT*YHe4
        dYHe3F = F[1]*Yp*YD +  (1/2)*F[2]*YD**2 - F[4]*YHe3*Yn - F[6]*YHe3*YD - F[7]*YHe4*YHe3
        dYHe4F = F[5]*YT*YD + F[6]*YHe3*YD - F[7]*YHe4*YHe3 - F[8]*YT*YHe4 + F[10]*YLi7*Yp
        dYBe7F = F[7]*YHe4*YHe3 - F[9]*YBe7*Yn
        dYLi7F = F[8]*YT*YHe4 + F[9]*YBe7*Yn - (1/2)*F[10]*YLi7*Yp

        # Contributions of the reverse reactions
        dYpR = R[0]*YD + R[1]*YHe3 - R[3]*Yp*YT - R[4]*Yp*YT - R[6]*YHe4*Yp - R[9]*YLi7*Yp + (1/2) * R[10]*YHe4**2
        dYnR = R[0]*YD - R[2]*YHe3*Yn + R[4]*Yp*YT - R[5]*YHe4*Yn + R[9]*YLi7*Yp
        dYDR = -R[0]*YD + R[1]*YHe3 + 2*R[2]*YHe3*Yn + 2*R[3]*Yp*YT + R[5]*YHe4*Yp + R[6]*YHe4*Yp
        dYTR = - R[3]*Yp*YT - R[4]*Yp*YT + R[5]*YHe4*Yp + R[8]*YLi7
        dYHe3R = -R[1]*YHe3 - R[2]*YHe3*Yn + R[4]*Yp*YT + R[6]*YHe4*Yp + R[7]*YBe7
        dYHe4R = -R[5]*YHe4*Yn - R[6]*YHe4*Yp + R[7]*YBe7 + R[8]*YLi7 -  R[10]*YHe4**2
        dYBe7R = -R[7]*YBe7 + R[9]*YLi7*Yp
        dYLi7R = -R[8]*YLi7 - R[9]*YLi7*Yp +  (1/2) * R[10]*YHe4**2

        # Total rate of change = forward + reverse
        dYp = dYpF + dYpR
        dYn = dYnF + dYnR
        dYD = dYDF + dYDR
        dYT = dYTF+dYTR
        dYHe3 = dYHe3F + dYHe3R
        dYHe4 = dYHe4F + dYHe4R
        dYBe7 = dYBe7F + dYBe7R
        dYLi7 = dYLi7F + dYLi7R

        return dYp, dYn, dYD, dYT, dYHe3, dYHe4, dYBe7, dYLi7


    # Solve the network in time. Radau handles stiff equations (Meador-Woodruff & Huterer 2024, Box 3).
    # dense_output=True also gives Y.sol(t), the abundances at any time; e.g. 4 * Y.sol(200)[5] is Y4 at 200 s.
    Y = solve_ivp(BBN, t[[0,-1]], X0, t_eval=t, dense_output=True, method='Radau',rtol=1e-10,atol=1e-12)

    return Y
