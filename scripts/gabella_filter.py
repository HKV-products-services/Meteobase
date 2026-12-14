"""
Gabella clutter filter (Gabella & Notarpietro, 2002) for gridded radar rainfall sums,
implemented in numpy/scipy only.

The algorithm is a 1-to-1 port of wradlib.classify.filter_gabella (MIT licence,
(c) wradlib developers) with ``cartesian=True``. The parts derived from wradlib remain
under the MIT licence below; the rest of this repository is licensed under GPL-3.0-or-later.

  Copyright (c) 2011-2025 wradlib developers

  Permission is hereby granted, free of charge, to any person obtaining a copy of this
  software and associated documentation files (the "Software"), to deal in the Software
  without restriction, including without limitation the rights to use, copy, modify,
  merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
  permit persons to whom the Software is furnished to do so, subject to the following
  conditions:

  The above copyright notice and this permission notice shall be included in all copies
  or substantial portions of the Software.

  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
  INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
  PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
  HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
  CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE
  OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

The filter has two parts:

  A) texture: per pixel, count the neighbours in a wsize x wsize window that are
     NOT more than ``tr1`` dB lower than the centre pixel. Isolated spikes have few
     such neighbours -> clutter if count < n_p.
  B) shape: per contiguous rain object, ratio area / boundary pixels. Small or thin
     objects (all edge, no interior) have a low ratio -> clutter if ratio < tr2.

Defaults follow the EURADCLIM description (Overeem et al.): rain rates converted
with Z = 200 R^1.6, nodata/undetect set to 0 mm/h before conversion, 5x5 window,
tr1 = 6 dBZ, n_p = 6, echo regions > 0 dBZ, tr2 = 1.3, clutter set to 0 mm/h,
nodata cells left untouched.

Difference: EURADCLIM filters instantaneous rain-rate images, here the filter is
applied to hourly sums (R = sum / duration_h), which are spatially smoother.

Data layout used by the train: table with time as index and pixel-id as columns
(hourly sums), plus a table with the RD (EPSG:28992) cell centres per pixel-id.
"""

import numpy as np
import pandas as pd
from scipy import ndimage


# --------------------------------------------------------------------------------------
# Core filter (2D arrays)
# --------------------------------------------------------------------------------------
def mm_to_pseudo_dbz(rain_mm, duration_h=1.0, dry_dbz=-np.inf, a=200.0, b=1.6):
    """
    Rainfall sum [mm] -> pseudo reflectivity [dBZ] via Z = a * R^b.

    Dry pixels (sum <= 0) get ``dry_dbz``; NaN (nodata) stays NaN. The default
    -inf equals 10*log10(Z) for R = 0, as in Overeem et al. (EURADCLIM).
    """
    rate = np.asarray(rain_mm, dtype=float) / duration_h
    dbz = np.full(rate.shape, np.nan)
    wet = rate > 0
    dbz[wet] = 10.0 * np.log10(a * rate[wet] ** b)
    dbz[rate <= 0] = dry_dbz
    return dbz


def gabella_texture(img, wsize=5, tr1=6.0, valid=None):
    """
    Part A: number of neighbours not more than tr1 lower than the centre pixel.

    valid : None (wradlib) or boolean array of pixels that count as neighbours. With
        ``valid`` the function returns (count, n_valid): only valid neighbours are counted,
        n_valid = number of valid neighbours. Pixels outside ``valid`` must be at least
        wsize // 2 away from the array edge (np.roll wraps around).
    """
    nn = wsize // 2
    if valid is not None:
        count = -valid.astype(int)  # compensates for the centre pixel itself
        n_valid = -valid.astype(int)
        with np.errstate(invalid="ignore"):
            for sy in range(-nn, nn + 1):
                img_y, valid_y = np.roll(img, sy, axis=0), np.roll(valid, sy, axis=0)
                for sx in range(-nn, nn + 1):
                    v = np.roll(valid_y, sx, axis=1)
                    count += v & ((img - np.roll(img_y, sx, axis=1)) < tr1)
                    n_valid += v
        return count, n_valid
    count = -np.ones(img.shape, dtype=int)  # -1 compensates for the centre pixel itself
    with np.errstate(invalid="ignore"):
        for sy in range(-nn, nn + 1):
            shifted_y = np.roll(img, sy, axis=0)
            for sx in range(-nn, nn + 1):
                count += (img - np.roll(shifted_y, sx, axis=1)) < tr1
    # np.roll wraps around: the outer nn rows/columns are never flagged
    count[:, :nn] = wsize**2
    count[:, -nn:] = wsize**2
    count[:nn, :] = wsize**2
    count[-nn:, :] = wsize**2
    return count


def gabella_area_ratio(img, thrsnorain=0.0):
    """Part B: per contiguous rain object the ratio area / boundary pixels."""
    conn = np.ones((3, 3))
    binimg = img > thrsnorain
    labelimg, nlabels = ndimage.label(binimg, conn)
    eroded = ndimage.binary_erosion(binimg, structure=conn)
    area = np.bincount(labelimg.ravel(), minlength=nlabels + 1)
    area_eroded = np.bincount(np.where(eroded, labelimg, 0).ravel(), minlength=nlabels + 1)
    boundary = area - area_eroded
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = area.astype(np.float32) / boundary
    return ratio[labelimg]


def filter_gabella(
    img, wsize=5, thrsnorain=0.0, tr1=6.0, n_p=6, tr2=1.3, use_texture=True, use_shape=True, valid=None
):
    """
    Gabella clutter mask for a 2D Cartesian (pseudo-)dBZ field.

    NaN (nodata) is treated as +inf, as wradlib does with rm_nans=True: a nodata
    neighbour never makes a pixel look like a spike.

    use_texture / use_shape switch part A (gradients) and part B (area ratio) on/off.

    valid : None (wradlib) or boolean array of pixels with data (e.g. the land set).
        Part A then only counts valid neighbours and scales n_p with their number:
        clutter if count < n_p * n_valid / (wsize**2 - 1), and only for pixels with at
        least n_p valid neighbours. Without it, pixels outside the data count as
        supporting neighbours, so a pixel with >= n_p of them can never be flagged.

    Returns a boolean array, True = clutter.
    """
    img = np.where(np.isnan(img), np.inf, img)
    clutter = np.zeros(img.shape, dtype=bool)
    if use_texture and valid is not None:
        count, n_valid = gabella_texture(img, wsize=wsize, tr1=tr1, valid=valid)
        clutter |= (n_valid >= n_p) & (count < n_p * n_valid / (wsize**2 - 1))
    elif use_texture:
        clutter |= gabella_texture(img, wsize=wsize, tr1=tr1) < n_p
    if use_shape:
        clutter |= np.abs(gabella_area_ratio(img, thrsnorain=thrsnorain)) < tr2
    return clutter


# --------------------------------------------------------------------------------------
# Pixel table <-> grid
# --------------------------------------------------------------------------------------
def pixel_grid_index(xy, cellsize=1000.0):
    """
    Row/column index of every pixel on a regular grid.

    xy : DataFrame, index = pixel-id, columns ['x', 'y'] (cell centres, EPSG:28992)
    Returns (row, col, shape).
    """
    col = (xy["x"] - xy["x"].min()) / cellsize
    row = (xy["y"].max() - xy["y"]) / cellsize
    if not (np.allclose(col, col.round()) and np.allclose(row, row.round())):
        raise ValueError("Pixels are not on a regular grid with this cellsize.")
    row = row.round().astype(int).to_numpy()
    col = col.round().astype(int).to_numpy()
    return row, col, (row.max() + 1, col.max() + 1)


def gabella_mask_array(
    values,
    row,
    col,
    shape,
    duration_h=1.0,
    dry_dbz=-np.inf,
    nodata_as_dry=True,
    wsize=5,
    tr1=6.0,
    n_p=6,
    tr2=1.3,
    use_texture=True,
    use_shape=True,
    scale_edges=True,
    protect_wet=None,
    protect_min=0.1,
):
    """
    Gabella clutter mask for a 2D array of rainfall sums (time x pixel).

    row, col, shape : grid position of every pixel (see pixel_grid_index).

    nodata_as_dry : True (EURADCLIM) treats NaN in ``values`` as 0 mm; False treats
        it as +inf (wradlib rm_nans), so nodata never causes a pixel to be flagged.
        Grid cells outside the pixel set (e.g. sea when only land cells are given)
        are always +inf: they are unknown, not dry, so coastal cells are not flagged
        because of them. Note that for part B they merge with adjacent rain objects.

    scale_edges : True: part A ignores cells outside the pixel set and scales n_p with
        the number of neighbours inside it (see filter_gabella ``valid``), so cells near
        the coast/border can be flagged too. False: outside cells count as supporting
        neighbours (old behaviour; cells with >= n_p outside neighbours never flagged).

    protect_wet : None or number of the wsize**2 - 1 neighbours (e.g. 16 of 24) that must be
        wet (> protect_min, in the units of ``values`` after scaling, i.e. mm) to protect a
        pixel: such a peak lies inside rain (convective core) and is not flagged. With
        scale_edges the number is scaled with the number of valid neighbours. Persistent
        clutter inside rain is left to the static mask.

    Returns a boolean array with the same shape as ``values``, True = clutter.
    Dry and nodata pixels are never flagged.
    """
    mask = np.zeros(values.shape, dtype=bool)
    nn = wsize // 2  # pad the grid so np.roll in part A never wraps pixels into a window
    row, col = row + nn, col + nn
    grid = np.empty((shape[0] + 2 * nn, shape[1] + 2 * nn))
    valid = None
    if scale_edges:
        valid = np.zeros(grid.shape, dtype=bool)
        valid[row, col] = True
    if protect_wet is not None:
        kernel = np.ones((wsize, wsize))
        kernel[nn, nn] = 0
        n_nb = wsize**2 - 1
        if valid is not None:
            n_nb = ndimage.convolve(valid.astype(float), kernel, mode="constant")[row, col]
        need = protect_wet * n_nb / (wsize**2 - 1)
    for i, hour in enumerate(values):
        if not np.nanmax(hour, initial=0.0) > 0:
            continue  # completely dry hour
        grid[:] = np.nan  # cells outside the pixel set
        grid[row, col] = np.nan_to_num(hour, nan=0.0) if nodata_as_dry else np.where(np.isnan(hour), np.inf, hour)
        dbz = mm_to_pseudo_dbz(grid, duration_h=duration_h, dry_dbz=dry_dbz)
        clutter = filter_gabella(
            dbz,
            wsize=wsize,
            thrsnorain=0.0,
            tr1=tr1,
            n_p=n_p,
            tr2=tr2,
            use_texture=use_texture,
            use_shape=use_shape,
            valid=valid,
        )
        mask[i] = clutter[row, col] & (hour > 0)
        if protect_wet is not None and mask[i].any():
            wet = np.nan_to_num(grid, nan=0.0, posinf=0.0) > protect_min
            n_wet = ndimage.convolve(wet.astype(float), kernel, mode="constant")[row, col]
            mask[i] &= n_wet < need
    return mask


def neighbour_mean_fill(values, replace, row, col, shape, wsize=5, max_wsize=11):
    """
    Replacement values for flagged pixels: mean of the donor pixels in a wsize x wsize window.

    values  : (time x pixel) array, NaN = nodata.
    replace : boolean array like ``values``, True = pixel to replace (clutter).
    Donors are pixels in the pixel set with data (not NaN) that are not replaced themselves;
    dry donors (0) count, so isolated speckle in a dry area becomes 0. If a window has no
    donors (e.g. inside a block of static cells) it is widened by 2 up to ``max_wsize``;
    still none -> NaN.

    Returns an array like ``values`` with the mean at the replaced pixels (NaN elsewhere),
    in the units of ``values``.
    """
    out = np.full(values.shape, np.nan)
    pad = max_wsize // 2
    r, c = row + pad, col + pad
    gshape = (shape[0] + 2 * pad, shape[1] + 2 * pad)
    for i in np.flatnonzero(replace.any(axis=1)):
        hour, rep = values[i], replace[i]
        donor = ~np.isnan(hour) & ~rep
        vsum = np.zeros(gshape); vsum[r, c] = np.where(donor, hour, 0.0)
        vcnt = np.zeros(gshape); vcnt[r, c] = donor
        todo = rep.copy()
        res = np.full(len(hour), np.nan)
        for w in range(wsize, max_wsize + 1, 2):
            k = np.ones((w, w))
            s = ndimage.convolve(vsum, k, mode="constant")[r, c]
            n = ndimage.convolve(vcnt, k, mode="constant")[r, c]
            ok = todo & (n > 0)
            res[ok] = s[ok] / n[ok]
            todo &= ~ok
            if not todo.any():
                break
        out[i] = res
    return out


def gabella_mask_table(rain, xy, cellsize=1000.0, **kwargs):
    """
    Gabella clutter mask for a table of rainfall sums.

    rain : DataFrame, index = time, columns = pixel-id, values = rainfall sum [mm]
    xy   : DataFrame, index = pixel-id, columns ['x', 'y'] (EPSG:28992)
    kwargs : see gabella_mask_array.

    Returns a boolean DataFrame with the same shape as ``rain``, True = clutter.
    """
    row, col, shape = pixel_grid_index(xy.loc[rain.columns], cellsize=cellsize)
    mask = gabella_mask_array(rain.to_numpy(dtype=float), row, col, shape, **kwargs)
    return pd.DataFrame(mask, index=rain.index, columns=rain.columns)


def static_clutter(rain, mask, min_frequency=0.25, min_wet_hours=50):
    """
    Pixels flagged as clutter in more than ``min_frequency`` of their wet hours
    (persistent clutter: wind farms, masts, buildings).

    Returns (static_mask, frequency) as Series indexed by pixel-id.
    """
    wet = rain > 0
    n_wet = wet.sum()
    frequency = (mask & wet).sum() / n_wet.where(n_wet > 0)
    static_mask = (frequency > min_frequency) & (n_wet >= min_wet_hours)
    return static_mask, frequency


def local_excess(x, y, total, exclude, radius=8000.0):
    """
    Ratio of each pixel's total to the median total of the pixels within ``radius``
    (same units as x/y), leaving out the pixels in ``exclude`` (e.g. clutter candidates).
    Persistent clutter adds rain to a few pixels, so their ratio is clearly > 1.
    """
    from scipy.spatial import cKDTree

    total = np.asarray(total, dtype=float)
    keep = ~np.asarray(exclude, dtype=bool)
    tree = cKDTree(np.column_stack([np.asarray(x)[keep], np.asarray(y)[keep]]))
    ref = total[keep]
    neighbours = tree.query_ball_point(np.column_stack([x, y]), r=radius)
    local = np.array([np.median(ref[n]) if len(n) else np.nan for n in neighbours])
    with np.errstate(divide="ignore", invalid="ignore"):
        return total / local


def apply_gabella(rain, xy, fill_value=0.0, static_frequency=None, **kwargs):
    """
    Full block for the train: per-hour Gabella mask, optionally + static clutter mask.

    fill_value       : value for clutter pixels; 0.0 as in EURADCLIM, np.nan to
                       exclude them from a later gauge adjustment instead.
    static_frequency : None (EURADCLIM) or e.g. 0.25 to also mask pixels that are
                       clutter in more than this fraction of their wet hours.

    Returns (rain_filtered, mask, frequency). Nodata (NaN) in ``rain`` stays NaN.
    """
    mask = gabella_mask_table(rain, xy, **kwargs)
    static_mask, frequency = static_clutter(rain, mask, min_frequency=static_frequency or 1.0)
    if static_frequency is not None:
        mask = mask | static_mask.to_numpy()[np.newaxis, :]
    rain_filtered = rain.mask(mask & rain.notna(), fill_value)
    return rain_filtered, mask, frequency
