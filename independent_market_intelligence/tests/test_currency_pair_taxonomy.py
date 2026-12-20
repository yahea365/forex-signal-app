from app.research.currency_pair_taxonomy import classify_currency_pair


def test_major_pairs_receive_overlapping_explicit_family_labels():
    assert classify_currency_pair("EURUSD") == [
        "COMMODITY_CURRENCY_PAIR", "EUROPEAN_CURRENCY_PAIR", "EUR_PAIR",
        "G10_MAJOR", "USD_QUOTE",
    ]
    assert "USD_BASE" in classify_currency_pair("USDJPY")
    assert "JPY_PAIR" in classify_currency_pair("USDJPY")


def test_g10_cross_and_nonstandard_symbols_are_not_misclassified():
    labels = classify_currency_pair("EURGBP")
    assert "G10_CROSS" in labels
    assert "EUR_PAIR" in labels
    assert "GBP_PAIR" in labels
    assert classify_currency_pair("USDMXN") == ["USD_BASE"]
    assert classify_currency_pair("DXY") == []
    assert classify_currency_pair("EUR/EUR") == []
