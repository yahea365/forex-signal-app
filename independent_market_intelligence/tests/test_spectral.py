import math
import pytest

from app.research.spectral import fourier_spectrum, haar_wavelet_energy, hilbert_analytic_signal


def sine_wave(n=128,period=16):
    return [math.sin(2*math.pi*index/period) for index in range(n)]


def test_fourier_finds_dominant_synthetic_period():
    result=fourier_spectrum(sine_wave(),top_k=3)
    assert result["status"]=="RESEARCH_ONLY"
    assert result["dominant_periods"][0]["period_observations"]==pytest.approx(16.0)
    assert result["fft_size_zero_padded"]==128


def test_haar_wavelet_reports_multiscale_detail_energy():
    result=haar_wavelet_energy(sine_wave(),levels=4)
    assert result["computed_levels"]==4
    assert all(0<=item["relative_detail_energy"]<=1 for item in result["detail_bands"])
    assert result["status"]=="RESEARCH_ONLY"


def test_hilbert_analytic_signal_has_expected_sine_amplitude():
    result=hilbert_analytic_signal(sine_wave())
    assert result["last_instantaneous_amplitude"]==pytest.approx(1.0,abs=1e-8)
    assert -180<=result["last_instantaneous_phase_degrees"]<=180


def test_spectral_methods_reject_constant_or_short_series():
    with pytest.raises(ValueError):
        fourier_spectrum([1.0]*32)
    with pytest.raises(ValueError):
        haar_wavelet_energy([float(i) for i in range(8)])
