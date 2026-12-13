"""Agreement statistics, written out so they can be checked."""


def quadratic_kappa(a: list, b: list, levels=(1, 2, 3, 4, 5)):
    """Cohen's kappa with quadratic weights. None if neither rater varies."""
    n = len(a)
    if not n or n != len(b):
        return None
    observed = sum((x - y) ** 2 for x, y in zip(a, b)) / n
    pa = {k: a.count(k) / n for k in levels}
    pb = {k: b.count(k) / n for k in levels}
    expected = sum(pa[i] * pb[j] * (i - j) ** 2 for i in levels for j in levels)
    return 1 - observed / expected if expected else None


def icc_2_1(rows: list):
    """ICC(2,1): two-way random effects, absolute agreement, single rater. rows = [[rater1, rater2, ...], ...]."""
    n = len(rows)
    k = len(rows[0]) if rows else 0
    if n < 2 or k < 2:
        return None
    grand = sum(map(sum, rows)) / (n * k)
    ss_rows = k * sum((sum(r) / k - grand) ** 2 for r in rows)
    ss_cols = n * sum((sum(r[j] for r in rows) / n - grand) ** 2 for j in range(k))
    ss_total = sum((v - grand) ** 2 for r in rows for v in r)
    ms_rows, ms_cols = ss_rows / (n - 1), ss_cols / (k - 1)
    ms_error = (ss_total - ss_rows - ss_cols) / ((n - 1) * (k - 1))
    denominator = ms_rows + (k - 1) * ms_error + k * (ms_cols - ms_error) / n
    return (ms_rows - ms_error) / denominator if denominator else None
