"""Deterministic Fourier, Haar-wavelet and Hilbert research diagnostics."""
from __future__ import annotations

from math import cos, pi, sin, sqrt
from statistics import mean
from typing import Iterable


def _finite(values: Iterable[float], minimum: int = 16) -> list[float]:
    data=[float(value) for value in values]
    if len(data)<minimum:
        raise ValueError(f"at least {minimum} ordered observations are required")
    if any(not __import__("math").isfinite(value) for value in data):
        raise ValueError("observations must be finite")
    if max(data)-min(data)<=1e-15:
        raise ValueError("observations must contain non-zero variation")
    return data


def _fft(values: list[complex], inverse: bool = False) -> list[complex]:
    n=len(values)
    if n==0 or n&(n-1):
        raise ValueError("FFT input length must be a positive power of two")
    output=list(values)
    j=0
    for i in range(1,n):
        bit=n>>1
        while j&bit:
            j^=bit
            bit>>=1
        j^=bit
        if i<j:
            output[i],output[j]=output[j],output[i]
    length=2
    sign=1.0 if inverse else -1.0
    while length<=n:
        angle=sign*2*pi/length
        root=complex(cos(angle),sin(angle))
        half=length//2
        for start in range(0,n,length):
            factor=1+0j
            for offset in range(half):
                even=output[start+offset]
                odd=output[start+offset+half]*factor
                output[start+offset]=even+odd
                output[start+offset+half]=even-odd
                factor*=root
        length*=2
    if inverse:
        output=[value/n for value in output]
    return output


def fourier_spectrum(values: Iterable[float], top_k: int = 5) -> dict:
    data=_finite(values)
    if not isinstance(top_k,int) or not 1<=top_k<=20:
        raise ValueError("top_k must be between 1 and 20")
    centered=[value-mean(data) for value in data]
    n=len(centered)
    window=[0.5-0.5*cos(2*pi*i/(n-1)) for i in range(n)]
    normalization=max(sum(window),1e-15)
    weighted=[centered[i]*window[i] for i in range(n)]
    fft_size=1<<(n-1).bit_length()
    transformed=_fft([complex(value,0.0) for value in weighted]+[0j]*(fft_size-n))
    peaks=[]
    for index in range(1,fft_size//2+1):
        amplitude=2*abs(transformed[index])/normalization
        if amplitude>0:
            peaks.append({"frequency_cycles_per_observation":index/fft_size,
                          "period_observations":fft_size/index,
                          "amplitude":amplitude})
    peaks.sort(key=lambda item:item["amplitude"],reverse=True)
    return {
        "method":"windowed_fast_fourier_transform",
        "observations":n,
        "fft_size_zero_padded":fft_size,
        "window":"Hann",
        "dominant_periods":peaks[:top_k],
        "status":"RESEARCH_ONLY",
        "limitations":["spectral peaks are descriptive and do not establish predictive cycles",
                       "zero-padding interpolates the spectrum but adds no information",
                       "finite-window leakage and regime changes can distort peak estimates"],
    }


def haar_wavelet_energy(values: Iterable[float], levels: int = 4) -> dict:
    data=_finite(values)
    if not isinstance(levels,int) or not 1<=levels<=8:
        raise ValueError("levels must be between 1 and 8")
    approximation=[value-mean(data) for value in data]
    total_energy=sum(value*value for value in approximation)
    details=[]
    root2=sqrt(2.0)
    for level in range(1,levels+1):
        if len(approximation)<2:
            break
        even_length=len(approximation)-(len(approximation)%2)
        current=approximation[:even_length]
        next_approx=[]
        detail=[]
        for index in range(0,even_length,2):
            left,right=current[index],current[index+1]
            next_approx.append((left+right)/root2)
            detail.append((left-right)/root2)
        energy=sum(value*value for value in detail)
        details.append({"level":level,"detail_energy":energy,
                        "relative_detail_energy":energy/total_energy if total_energy else 0.0,
                        "coefficients":len(detail)})
        approximation=next_approx
    return {
        "method":"haar_discrete_wavelet_transform",
        "observations":len(data),
        "requested_levels":levels,
        "computed_levels":len(details),
        "detail_bands":details,
        "remaining_approximation_coefficients":len(approximation),
        "status":"RESEARCH_ONLY",
        "limitations":["Haar basis is a simple discontinuous wavelet, not a universal basis",
                       "boundary handling drops an unmatched final coefficient at each level",
                       "scale energy is descriptive and is not a forecast by itself"],
    }


def hilbert_analytic_signal(values: Iterable[float]) -> dict:
    data=_finite(values)
    centered=[value-mean(data) for value in data]
    n=len(centered)
    fft_size=1<<(n-1).bit_length()
    spectrum=_fft([complex(value,0.0) for value in centered]+[0j]*(fft_size-n))
    analytic_spectrum=[]
    for index,value in enumerate(spectrum):
        if index==0 or (fft_size%2==0 and index==fft_size//2):
            multiplier=1.0
        elif index<fft_size//2:
            multiplier=2.0
        else:
            multiplier=0.0
        analytic_spectrum.append(value*multiplier)
    analytic=_fft(analytic_spectrum,inverse=True)
    last=analytic[n-1]
    amplitude=abs(last)
    phase=__import__("cmath").phase(last)
    return {
        "method":"fft_based_hilbert_analytic_signal",
        "observations":n,
        "fft_size_zero_padded":fft_size,
        "last_instantaneous_amplitude":amplitude,
        "last_instantaneous_phase_radians":phase,
        "last_instantaneous_phase_degrees":phase*180/pi,
        "last_analytic_real":last.real,
        "last_analytic_imaginary":last.imag,
        "status":"RESEARCH_ONLY",
        "limitations":["phase and amplitude near finite-window edges are boundary-sensitive",
                       "instantaneous phase is unstable when analytic amplitude approaches zero",
                       "phase rotation does not prove a stable or tradable cycle"],
    }


def signal_processing_diagnostics(values: Iterable[float]) -> dict:
    data=_finite(values)
    return {
        "status":"RESEARCH_ONLY",
        "fourier":fourier_spectrum(data),
        "wavelet":haar_wavelet_energy(data),
        "hilbert":hilbert_analytic_signal(data),
        "decision_role":"descriptive diagnostics only; no signal voting or evidence-gate override",
    }
