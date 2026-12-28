'''
bbn_core.py: Big Bang Nucleosynthesis (BBN) with a variable weak scale.

Adapted from BBN-simple (Meador-Woodruff), with updated REACLIB rates, so that the
Higgs VEV `v` and the neutron-proton mass difference `Q` can be changed and their
effect on the light-element abundances (mainly helium-4, Y4) can be studied.

How the calculation proceeds (one call to BBN_evolution):
    1. Background:      photon temperature T -> neutrino temperature Tnu and time t
                        (Friedmann equation + energy conservation)
    2. Weak rates:      n <-> p conversion rates as functions of T and Tnu
    3. Initial values:  starting n/p fractions and NSE abundances of the nuclei
    4. Network:         solve the 11-reaction nuclear network in time

How to use it:
    import bbn_core as bbn
    bbn.set_params(v=2*bbn.v0, Q=1.1)       # change any constants by name (optional); all the
                                            # others go back to their original values
    Y = bbn.BBN_evolution(T)                # T: array of photon temperatures [MeV], high -> low
    Y4 = 4 * Y.y[5][-1]                     # final helium-4 mass fraction

    The older style, bbn.v = 2 * bbn.v0, still works, but it does not update values that are
    computed from other constants (like h from eta0). set_params does. Avoid mixing the two:
    calling set_params also undoes any changes made in the older style.

Units: natural units (hbar = c = kB = 1) with energies in MeV, unless a comment says otherwise.
'''

# ===================================================================================== #
### IMPORT STATEMENTS ###
# ===================================================================================== #

import numpy as np
from scipy import interpolate                         # interp1d: functions of t built from arrays
from scipy.integrate import solve_ivp, quad           # ODE solver; numerical integration (for K)
from scipy.special import zeta, roots_laguerre        # Riemann zeta (for NSE); Gauss-Laguerre quadrature points

# ===================================================================================== #
### CONSTANTS ###
# ===================================================================================== #

## Numbers ##
pi = np.pi
zeta_3 = zeta(3) # Riemann zeta(3), appears in the photon number density

## Masses ##
me = 0.510998 # Mass of electron in [MeV/c^2]
mp = 938.272013 # Mass of proton in [MeV/c^2]
mn = 939.565346 # Mass of neutron in [MeV/c^2]
md = 1875.612793 # Mass of Deuterium in [MeV/c^2]
mt = 2808.920906 # Mass of Tritium in [MeV/c^2]
m3 = 2808.391383 # Mass of Helium-3 in [MeV/c^2]
m4 = 3727.379109 # Mass of Helium-4 (Alpha) in [MeV/c^2]
mli6 = 5603.05141 # Mass of Lithium-6 in [MeV/c^2]
mli7 = 6533.833166 # Mass of Lithium-7 in [MeV/c^2]
mbe7 = 6534.184060 # Mass of Beryllium-7 in [MeV/c^2]

Q0 = mn - mp # Real-world neutron - proton mass difference [MeV] (reference value, never changed)
Q = Q0 # Neutron - proton mass difference used in the calculation [MeV] (change this to vary mn - mp)

amu = 931.494003 # Atomic mass unit in [MeV/c^2]

## Energies ##
Bd = 2.224 # Binding Energy of Deuterium in [MeV]
Bt = 8.50 # Binding Energy of Tritium in [MeV]
B3 = 7.718 # Binding Energy of Helium-3 in [MeV]
B4 = 28.295 # Binding Energy of Helium-4 (Alpha) in [MeV]
Bli7 = 39.2 # Binding Energy of Lithium-7 in [MeV]
Bbe7=37.6 # Binding Energy of Beryllium-7 in [MeV]

## General Physical Units ##
hbar = 6.582e-22 # Reduced Planck constant h/2pi [MeV s]
G = 6.67e-45/hbar**2 # Gravitational Constant in [MeV^-4 s^-2] (= 0.0154)
c = 2.99e10 # Speed of Light [cm/s]
kB = 8.617e-11 # Boltzmann Constant [MeV/Kelvin]
NA = 6.022e23 # Avogadro's number [# molecules/mole]

## Particle Physics Units ##
gA = 1.26 # Axial vector correction for weak charge nucleon rxns between p and n. [scalar]
GF = 1.1663787e-5*1e-6 # Fermi coupling constant in [MeV^-2]
RadConst = (np.pi**2)/15 # Radiation constant for Radiation pressures [unitless]
v0 = 246 # Real-world Higgs VEV [GeV] (reference value, never changed)
v = v0 # Higgs VEV used in the calculation [GeV] (change this to vary the weak scale)

## Free Parameters ##
Neff = 3.046 # Effective number of neutrino species [unitless]
eta0 = 6.12e-10 # The present day ratio of baryons to photons [unitless, number density]
h = 3.3683e4 * eta0 # h is the baryon density constant from Kawano; it dictates how rhob evolves.


# ===================================================================================== #
### CHANGING PARAMETERS ###
# ===================================================================================== #
# Any constant above can be changed by name with set_params. Each call starts again from the
# values written above, so give all the changes in one call. Example:
#     bbn.set_params(v=2*bbn.v0, Q=1.1)
#     Y = bbn.BBN_evolution(T)
#     bbn.set_params()                     # back to the original values of all constants
#
# globals() (used below) is the dictionary {name: value} of this file's own variables.
# It always refers to bbn_core's variables, even when these functions are called from a notebook.

# Values that are computed from other constants are mentioned below
# since they can't be changed directly with set_params (e.g. h depends on eta0).

derived_value_names = ['h']


def update_derived_values():
    '''
    Recomputes the values that are computed from other constants, so that they stay
    consistent after a constant is changed. Called by set_params.
    Add a line here for any new value that depends on a changeable constant
    (and add its name to derived_value_names).

    Deliberately NOT recomputed here:
      Q0, v0              : real-world reference values, never changed
      Q                   : an independent parameter (changing mn does not change Q; set Q itself)
      G, zeta_3, RadConst : pure numbers / unit conversions

    INPUTS : none
    OUTPUTS : none (changes the module's variables)
    '''

    global h
    h = 3.3683e4 * eta0 # baryon density constant, depends on eta0


def numerical_constants():
    '''
    Collects every number defined at the top level of this file (masses, binding energies,
    v, Q, eta0, ...), with its current value.

    INPUTS : none
    OUTPUTS : dictionary {name: value}
    '''
    constants = {}
    for name, value in globals().items():
        if isinstance(value, (int, float)): # keep only numbers (skips functions, modules, lists)
            constants[name] = value
    return constants

# The original value of every constant, taken once when this file is imported.
# set_params uses it to undo any changes.
default_param_values = numerical_constants()


def set_params(**changes):
    '''
    Sets one or more constants for the calculations that follow, e.g.
        set_params(v=2*v0, Q=1.1)
    Every constant that is NOT given goes back to its original value, so give all the changes
    in one call, as above. They do not add up over several calls:
        set_params(v=2*v0)
        set_params(Q=1.1)       # v is back to v0 here
    The values stay in effect until the next call of set_params. Calling set_params() with
    nothing given restores all the original values.

    INPUTS :
    **changes : name=value pairs (Python collects them into a dictionary {name: value}).
                Each name must be a numerical constant defined in this file.

    OUTPUTS : none (changes the module's variables)

    Raises an error, and changes nothing, if a name is not a constant (e.g. a typo)
    or is a derived value like h.
    '''
    # First check all the names, so that nothing is changed if any of them is wrong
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
    Converts a temperature from units of 10^9 Kelvin (T9) to MeV.

    INPUT :
    T : temperature in [10^9 K]

    OUTPUT :
    temperature in [MeV]
    '''
    K = 8.619e-5 # 1 Kelvin to eV/kB
    K9 = K*1e9 # 10^9 Kelvin in eV/kB
    MeV = K9/1e6 # 10^9 Kelvin in MeV/kB
    return MeV*T

def MeVtoK9(T):
    '''
    Converts a temperature from MeV to units of 10^9 Kelvin (T9).

    INPUT :
    T : temperature in [MeV]

    OUTPUT :
    temperature in [10^9 K]
    '''
    eV = 1/(8.619e-5) # 1 eV/kB to Kelvin
    MeV = eV*1e6 # Converting MeV to eV/kB
    K9 = MeV/1e9 # Converting Kelvin to 10^9 Kelvin
    return K9*T

def MeVtoK(T):
    '''
    Converts a temperature from MeV to Kelvin.

    INPUT :
    T : temperature in [MeV]

    OUTPUT :
    temperature in [K]
    '''
    eV = 1/(8.619e-5) # 1 eV/kB to Kelvin
    MeV = eV*1e6 # Converting MeV to eV/kB
    return MeV*T


# ===================================================================================== #
### BACKGROUND: ENERGY DENSITIES, TEMPERATURES AND TIME ###
# ===================================================================================== #

# A note on Gauss-Laguerre (GL) quadrature, used in ElectronPositron and WeakRate:
# roots_laguerre(N) gives N points y_i and weights w_i such that
#     integral_0^inf e^(-y) g(y) dy  ≈  sum_i w_i g(y_i).
# To integrate a function f(y) without the e^(-y) factor, we write f = e^(-y) * (f e^y),
# i.e. multiply the integrand by e^(y) ("reweighting") and then take the weighted sum.

# Equations 18 and 19:
def ElectronPositron(T):
    '''
    Energy density, pressure and specific heat of the electron-positron plasma at photon
    temperature T, computed with Gauss-Laguerre quadrature over the momentum y = p/T.

    INPUT :
    T : photon temperature in [MeV] (number or 1xn ndarray)

    OUTPUTS :
    rhoe    : e+e- energy density [MeV^4]
    Pe      : e+e- pressure [MeV^4]
    drhoedT : T * d(rhoe)/dT [MeV^4], used for dTnu/dT and dt/dT in Friedmann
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

    # Have to reweight for GL quadrature
    rhoe_integrand = rhoe_numerator/rhoe_denominator * np.exp(y)

    # Approximates the integral by a finite sum in quadrature
    rhoe_integral = np.dot(rhoe_integrand, weights)

    # Full expression with coefficient
    rhoe = T**4 * (2/pi**2) * rhoe_integral

    # Pressure: integrand y^4 / (E (e^E + 1))
    Pe_numerator = y**2
    Pe_denominator = dist * (np.exp(dist) + 1)

    # Likewise, weight for GL quadrature
    Pe_integrand = y**2*Pe_numerator/Pe_denominator * np.exp(y)
    Pe_integral = np.dot(Pe_integrand, weights)

    # Full expression with coefficient
    Pe = T**4 * (2/(3 * pi**2)) * Pe_integral

    # T*Derivative of rhoe with respect to temperature. Specific heat, which is used to compute the derivatives dTnu/dT and dT/dt
    drhoedT_integrand = y**2 * dist**2  * np.exp(dist) /(rhoe_denominator) * np.exp(y)/(rhoe_denominator)
    drhoedT_integral = np.dot(drhoedT_integrand,weights)
    drhoedT = T**4 * (2/pi**2) * drhoedT_integral

    return rhoe, Pe, drhoedT

# Equations 11 and 12:
def Photon(T):
    '''
    Photon energy density and pressure (blackbody radiation) at temperature T.

    INPUT :
    T : photon temperature in [MeV] (number or 1xn ndarray)

    OUTPUTS :
    rhogamma : photon energy density [MeV^4]
    Pgamma   : photon pressure [MeV^4]
    '''

    rhogamma = pi**2/15 * T**4
    Pgamma = rhogamma/3

    return rhogamma, Pgamma

def Neutrino(Tnu):
    '''
    Energy density and pressure of Neff species of (massless) neutrinos plus antineutrinos
    at neutrino temperature Tnu. The 7/8 accounts for them being fermions.

    INPUT :
    Tnu : neutrino temperature in [MeV]

    OUTPUTS :
    rhoneutrino : neutrino energy density [MeV^4]
    Pneutrino   : neutrino pressure [MeV^4]
    '''
    rhoneutrino =7/8*pi**2/15 *Neff* Tnu**4
    Pneutrino = rhoneutrino/3

    return rhoneutrino, Pneutrino

def Friedmann(T, state):
    '''
    Right-hand side of the background equations, written with the photon temperature T
    as the "time" variable (so it can be passed to solve_ivp, integrating T from high to low).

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

    # Hubble rate from the Friedmann equation, H^2 = (8 pi G / 3) * rho_total  [1/s]
    H = np.sqrt(rhoe + rhonu + rhog) * np.sqrt(8*pi*G/3)

    # Energy conservation for the photon + e+e- plasma (neutrinos are decoupled)
    drhodt = -3*H*(rhoe +rhog + Pe + Pg) # Continuity equation: drho_total/dt

    # Chain rule: dt/dT = (drho/dT) / (drho/dt)
    dtdT = drhodT/drhodt

    # Decoupled neutrinos just redshift, Tnu ∝ 1/a, so dTnu/dt = -H Tnu
    dTnudT = -H*Tnu*dtdT

    return [dTnudT,dtdT]


# ===================================================================================== #
### WEAK RATES AND THE NEUTRON/PROTON EVOLUTION ###
# ===================================================================================== #

# Equations 27 and 28:
def WeakRate(T,Tnu):
    '''
    Weak interaction rates for n -> p and p -> n (all the processes n + nu <-> p + e,
    n + e+ <-> p + anti-nu, n <-> p + e + anti-nu combined), computed with Gauss-Laguerre
    quadrature. Uses the module values of v and Q.

    INPUTS :
    T   : photon temperature in [MeV] (1xn ndarray)
    Tnu : neutrino temperature in [MeV] (1xn ndarray)

    OUTPUTS :
    lnp : n -> p rate [1/s] (1xn ndarray)
    lpn : p -> n rate [1/s] (1xn ndarray)
    '''

    # Neutron lifetime, scaled with the Higgs VEV v and the mass difference Q [s]
    taun = 880 * (v/v0)**4 * (Q0/Q)**5 # Average lifetime of a neutron before decay [s]

    # Mass difference in units of the electron mass
    q = Q/me

    # The normalization coefficient K, fixed so that the free neutron decay rate is 1/taun:
    #     K = 1 / (taun * f(q)),   f(q) = integral_1^q sqrt(x^2 - 1) x (q - x)^2 dx
    K = 1/(quad(lambda x: np.sqrt(x**2-1)*x*(q-x)**2, 1, q, epsabs=1e-10, epsrel=1e-10)[0])* (1/taun)

    # Quadrature setup
    N = 64
    points, weights = roots_laguerre(N)

    # Shorthands: x = electron energy / me, z = me/T, znu = me/Tnu
    z = np.expand_dims(me/(T),-1)
    x = points + 1 #Shift integral from 0 to infinity to 1 to infinity.
    znu = np.expand_dims(me/(Tnu), -1)

    # p -> n rate: define both integrals, sum, and normalize
    int1 = (x*(x+q)**2 * (x**2 - 1)**(1/2))
    denom1 = ((1+np.exp(-x*z))*(1+np.exp((x+q)*znu)))
    int2 = (x*(x-q)**2 * (x**2 - 1)**(1/2))
    denom2 = ((1+np.exp(x*z))*(1+np.exp(-(x-q)*znu)))

    lpn = K*(int1/denom1+int2/denom2)

    # n -> p rate: likewise for reverse
    rint1 = (x*(x-q)**2 * (x**2 - 1)**(1/2))
    rdenom1 = ((1+np.exp(-x*z))*(1+np.exp((x-q)*znu)))

    rint2 = (x*(x+q)**2 * (x**2 - 1)**(1/2))
    rdenom2 =((1+np.exp(x*z))*(1+np.exp((-(x+q))*znu)))

    lnp = K*(rint1/rdenom1 + rint2/rdenom2)

    # Weight for GL Quadrature (the shift x = y + 1 turns e^(y) into e^(x-1))
    lnp = lnp*np.exp(x-1)
    lpn = lpn*np.exp(x-1)

    # Approximates the integral
    lnp = np.dot(lnp, weights)
    lpn = np.dot(lpn,weights)

    return lnp, lpn


def n_p_abundance(T, state):
    '''
    Right-hand side of the ODEs for time, neutrino temperature and the neutron and proton
    fractions, with the photon temperature T as the "time" variable. Only the weak n <-> p
    reactions are included (no nuclei), so it describes the n/p evolution on its own.

    INPUTS :
    T     : photon temperature [MeV]
    state : [t, Tnu, X_n, X_p], time [s], neutrino temperature [MeV], neutron and proton fractions

    OUTPUTS :
    [dt/dT, dTnu/dT, dX_n/dT, dX_p/dT]
    '''

    t, Tnu, X_n, X_p = state

    # Weak conversion rates at this temperature [1/s]
    lambda_n2p, lambda_p2n = WeakRate(T, Tnu)

    # Background evolution: how t and Tnu change with T
    dTnu_dT, dt_dT = Friedmann(T, [Tnu, t])

    # Differential equations for the abundances of neutrons and protons
    # (gain from the other species minus loss to it, converted from d/dt to d/dT)
    dXn_dT = ( lambda_p2n * X_p - lambda_n2p * X_n ) * dt_dT

    dXp_dT = ( lambda_n2p * X_n - lambda_p2n * X_p ) * dt_dT

    return [dt_dT, dTnu_dT, dXn_dT, dXp_dT]


def np_evolution(T):
    '''
    Evolution of time, neutrino temperature and the neutron and proton fractions over the
    photon temperatures T, with only the weak n <-> p reactions (no nuclei).
    Uses the module values of v and Q.

    INPUT :
    T : array of photon temperatures [MeV], from high to low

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

    t_as_func_of_T = interpolate.interp1d(T, t, kind='linear', fill_value='extrapolate')


    # Step 2: initial abundances of n and p (freeze-out formula, including neutron decay)
    def n_p_initial_abundance(Temp):
        '''
        Neutron and proton fractions at photon temperature Temp [MeV], from the freeze-out
        temperature T_fo and neutron decay (both scaled with v/v0).
        Returns (X_n, X_p).
        '''

        T_fo = 0.9 * (v/v0)**(4/3) # freeze-out temperature [MeV]
        Gamma_n = 1/880 * (v/v0)**4 # neutron decay rate [1/s]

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
    Forward and reverse rates of the 11 nuclear reactions, from the REACLIB database fits.

    INPUTS :
    T9   : photon temperature in [10^9 K] (number or ndarray)
    Tnu9 : neutrino temperature in [10^9 K] (not used; kept so existing calls still work)

    OUTPUTS :
    [ForwardRate, ReverseRate] : each an [11 x n] ndarray, one row per reaction (order as
                                 listed below), multiplied by the baryon density so that
                                 they can be used directly in the network equations
    """

    # A word of warning to those who want to code this-- Use an Einstein sum. Especially for bigger networks/stellar nucleosynthesis.
    # This representation is simply to demonstrate the network structure.

    # Baryon mass density, rho_b = h * T9^3  [g/cm^3]
    rhob = h*(T9)**3

    T9 = np.asarray(T9)

    # All updated rate parameters from the Reaclib DB.

    # Temperature terms used by all the fits below, so they are computed once here.
    # T9 is clipped to [1e-3, 10] because the fits blow up (up or down) for T9 above ~10.
    T9_fit = np.clip(T9, 1e-3, 10)
    T913_fit = T9_fit**(1/3)
    T953_fit = T9_fit**(5/3)
    logT9_fit = np.log(T9_fit)

    def fit(a0, a1, a2, a3, a4, a5, a6):
        '''
        One REACLIB fit term, as a function of its 7 coefficients a0 ... a6:
            exp(a0 + a1/T9 + a2/T9^(1/3) + a3*T9^(1/3) + a4*T9 + a5*T9^(5/3) + a6*ln(T9))
        Uses the (clipped) temperature terms computed just above.
        Returns the value of the term at T9 (same shape as T9).
        Some reactions are a sum of several such terms.
        '''
        return np.exp(a0 + a1/T9_fit + a2/T913_fit + a3*T913_fit
                    + a4*T9_fit + a5*T953_fit + a6*logT9_fit)

    # Forward Rates are polynomial fits
    # They are reaction cross-sections, <sigma v> * NA  [cm^3 / (s mol)]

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

    # Equation 40: forward rates = cross-section * baryon density
    ForwardRate = (crosssection)*rhob

    # Energy released (Q-value) of each reaction in MeV, converted to T9 units
    mass_excess = MeVtoK9(np.array([
        2.22457,5.493, 3.2689 ,4.03266,0.7638, 17.589 , 18.353, 1.5861,2.467, 1.644, 17.347
        ]))

    # Masses of the particles in atomic mass units
    an, ap, ad, at, a3, a4, ali7, abe7 = np.array([mn, mp, md, mt, m3, m4, mli7, mbe7])/amu

    # Reverse-rate prefactors from detailed balance (reverse = prefactor * forward)
    conversion = 0.98677e10
    prefactors = np.array([

        # A = 1 for p & n, = 2 for D, = 3 for T & He3, = 4 for He4, = 7 for Be7 and Li7
        # g = 2 for n,p, T, He3, g=3 for D, g=1 for He4, g=4 for Li7 and Be7.
        # Below is (g)*(A)^3/2 * exp(-Q/T) and, in the case of photon emission, multiplied by the corrective factor in Eq. 42.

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

    # Equations 41 and 42:
    ReverseRate = prefactors*ForwardRate

    return np.asarray([ForwardRate, ReverseRate])


# ===================================================================================== #
### FULL BBN EVOLUTION (THE NUCLEAR NETWORK) ###
# ===================================================================================== #

def BBN_evolution(T):
    '''
    Full BBN calculation: background, weak rates, initial abundances and the 11-reaction
    nuclear network. Uses the module values of v and Q.

    INPUT :
    T : array of photon temperatures [MeV], from high to low (e.g. np.geomspace(10, 1e-3, 1024))

    OUTPUT :
    Y : the solve_ivp result. Y.t is time [s], and Y.y[i] is the abundance of species i
        over time, in the order (p, n, D, T, He3, He4, Be7, Li7).
        Mass fraction = abundance * mass number, e.g. Y4 = 4 * Y.y[5][-1].
    '''

    # Background (t, Tnu) and n/p fractions over T
    t, Tnu, X_n, X_p = np_evolution(T)

    # Temperatures in units of 10^9 K, as used by the REACLIB rates
    T9i = MeVtoK9(T[0])
    T9 = MeVtoK9(T)
    Tnu9 = MeVtoK9(Tnu)

    ### NUCLEAR STATISTICAL EQUILIBRIUM (NSE) ###
    def NSEAbundances(T,Bind, A, g_spin):
        '''
        Abundance of a nucleus in nuclear statistical equilibrium (NSE), per unit of
        (Xp^Z * Xn^(A-Z)) — the caller multiplies by those factors.

        INPUTS :
        T      : temperature in [MeV]
        Bind   : binding energy of the nucleus in [MeV]
        A      : mass number of the nucleus
        g_spin : spin degeneracy of the nucleus (2s + 1)

        OUTPUT :
        XA : NSE abundance factor [unitless]
        '''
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


    # Obtaining the weak rates
    weak_np, weak_pn = WeakRate(T, Tnu)

    # Obtaining the strong rates

    ForwardRate, ReverseRate = StrongRates(T9, Tnu9)


    # The network is solved in time t, so T9, Tnu9 and the weak rates are turned into
    # functions of t by interpolation
    interpolation = interpolate.interp1d(t, [T9, Tnu9, weak_np, weak_pn], 'cubic',fill_value='extrapolate')


    def BBN(t,Y):
        '''
        Right-hand side of the nuclear network: the rate of change of each abundance.

        INPUTS :
        t : time [s]
        Y : abundances (Yp, Yn, YD, YT, YHe3, YHe4, YBe7, YLi7)

        OUTPUT :
        dY/dt for each abundance, in the same order

        Reactions (forward <--> reverse). Rows of F and R start at 0, while the reaction
        numbers in StrongRates start at 1, so row F[i] is reaction number i+1:
            F[0],  R[0]  :  1. p + n     <--> D + γ
            F[1],  R[1]  :  2. D + p     <--> He3 + γ
            F[2],  R[2]  :  3. D + D     <--> n + He3
            F[3],  R[3]  :  4. D + D     <--> p + T
            F[4],  R[4]  :  5. He3 + n   <--> p + T
            F[5],  R[5]  :  6. T + D     <--> n + He4
            F[6],  R[6]  :  7. He3 + D   <--> p + He4
            F[7],  R[7]  :  8. He3 + He4 <--> Be7 + γ
            F[8],  R[8]  :  9. T + He4   <--> Li7 + γ
            F[9],  R[9]  : 10. Be7 + n   <--> p + Li7
            F[10], R[10] : 11. Li7 + p   <--> He4 + He4
        '''

        Yp, Yn, YD, YT, YHe3, YHe4, YBe7, YLi7 = Y

        # Temperatures and weak rates (n -> p: lam_np, p -> n: lam_pn) at this time
        T9,Tnu9,lam_np,lam_pn = interpolation(t)

        # Forward (F) and reverse (R) nuclear reaction rates at this temperature
        F, R = StrongRates(T9,Tnu9)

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


    ### SOLVING THE ODE ###
    # t_eval=t stores the abundances at the times in t (a table: Y.t and Y.y).
    # dense_output=True also gives Y.sol, a function that returns the abundances at any time
    # within the run, without having to interpolate the table yourself. It does not change
    # Y.t or Y.y. Example, helium-4 mass fraction at 200 s:
    #     4 * Y.sol(200)[5]
    
    Y = solve_ivp(BBN, t[[0,-1]], X0, t_eval=t, dense_output=True, method='Radau',rtol=1e-10,atol=1e-12)

    return Y
