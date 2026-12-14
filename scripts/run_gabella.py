"""
Apply the Gabella clutter filter to a Meteobase-style hourly radar file.

Input  : CSV without header, one row per hour, one column per land cell (NA = nodata),
         e.g. Z:/PR/5635_10/gabella/2014_data_01h.dat
Cells  : cells_hires_RD_all.dat (tab separated); the data columns are the cells with
         land == 1, in file order.
Output : same format as the input. Hours without clutter are copied verbatim; in other
         hours only the clutter values are replaced by --fill. Also written:
         <output>_clutterfreq.csv with per cell the number of wet and flagged hours.

The file is processed line by line in blocks of hours, so memory use stays limited.

Static clutter mask (--static-frequency F): cells flagged in more than F of their wet
hours (and wet in >= --static-min-wet hours) are persistent clutter (masts, wind farms,
buildings) and get --fill in EVERY hour, also dry ones. The frequencies are taken from
--static-from (a _clutterfreq.csv of an earlier run with the same filter settings) or,
without it, from an extra first pass over the file. The cells used are written to
<output>_staticmask.csv.
--static-excess E (e.g. 1.1) additionally requires that a cell's annual total is at least
E x the median total of the non-candidate cells within --static-radius (default 8000 m):
cells that are flagged often but get no extra rain are not masked.
--static-excess-only E2 (e.g. 2): also mask cells whose total is >= E2 x the local median (excluding the
static cells and cells >= 1.3 x), whatever their flag frequency: large clutter blobs (Maasvlakte, Wadden)
look smooth to part A and are hardly flagged.

--protect-wet N (e.g. 16): a flagged cell is kept when at least N of its 24 neighbours are wet
(> --protect-min mm), i.e. a peak inside rain (convective core). The static mask is always
derived from the unprotected filter (first pass, written to <output>_clutterfreq_pass1.csv),
so persistent clutter inside rain is still masked.

--static-switch-hour H + --static-before CSV (radar change De Bilt -> Herwijnen, 1 March 2017): the static
mask of this file is derived from rows >= H only (first pass); rows < H get the mask of CSV (e.g. the
_clutterfreq_pass1.csv of the previous year, same criteria), written to <output>_staticmask_before.csv.

--fill mean: flagged cells (hourly filter and static mask) get the mean of the unflagged cells with
data in their --fill-wsize x --fill-wsize window (default 5 = 5x5 km), rounded to the integer unit of
the file (0.01 mm). Dry neighbours count (speckle in a dry area -> 0). Windows without donors are
widened up to 11x11; still none -> NA. Nodata (NA) in the input stays NA.

Example (part A only, as agreed for the first run):
    python run_gabella.py Z:/PR/5635_10/gabella/2014_data_01h.dat Z:/PR/5635_10/gabella/cells_hires_RD_all.dat ^
        Z:/PR/5635_10/gabella/output/2014_data_01h_gabella_A_NA.dat --no-shape --scale 0.01 --fill NA
"""

import argparse
import time
from itertools import islice
from pathlib import Path

import numpy as np
import pandas as pd

from gabella_filter import gabella_mask_array, local_excess, neighbour_mean_fill, pixel_grid_index


def read_land_cells(path):
    cells = pd.read_csv(path, sep="\t", usecols=["cellnr", "land", "rdx", "rdy"])
    land = cells[cells["land"] == 1].reset_index(drop=True)
    return pd.DataFrame({"cellnr": land["cellnr"], "x": land["rdx"], "y": land["rdy"]})


def parse_line(line):
    return np.array(line.rstrip("\r\n").replace("NA", "nan").split(","), dtype=np.float64)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data")
    p.add_argument("cells")
    p.add_argument("output")
    p.add_argument("--no-texture", action="store_true", help="switch off part A (gradients)")
    p.add_argument("--no-shape", action="store_true", help="switch off part B (area/boundary ratio)")
    p.add_argument("--fill", default="0",
                   help="text written for clutter cells, e.g. 0 or NA, or 'mean' = mean of the unflagged "
                        "neighbours in a --fill-wsize window (default 0)")
    p.add_argument("--fill-wsize", type=int, default=5, help="window size [cells] for --fill mean (default 5)")
    p.add_argument("--no-edge-scaling", action="store_true",
                   help="old behaviour: cells outside the land set count as supporting neighbours in part A, "
                        "so cells near coast/border are never flagged (default: ignore them and scale n_p)")
    p.add_argument("--nodata-neutral", action="store_true",
                   help="treat NA as +inf instead of 0 mm (EURADCLIM: 0 mm)")
    p.add_argument("--scale", type=float, default=1.0, help="multiply data by this to get mm (default 1)")
    p.add_argument("--wsize", type=int, default=5)
    p.add_argument("--tr1", type=float, default=6.0)
    p.add_argument("--n-p", type=int, default=6)
    p.add_argument("--tr2", type=float, default=1.3)
    p.add_argument("--chunk", type=int, default=100, help="hours per block")
    p.add_argument("--static-frequency", type=float, default=None,
                   help="also mask cells flagged in more than this fraction of their wet hours, in all hours")
    p.add_argument("--static-min-wet", type=int, default=50, help="minimum wet hours for the static mask")
    p.add_argument("--static-from", default=None, help="_clutterfreq.csv to take the static mask from")
    p.add_argument("--static-excess", type=float, default=None,
                   help="also require total >= this x local median total (e.g. 1.1)")
    p.add_argument("--static-radius", type=float, default=8000.0, help="radius [m] for the local median")
    p.add_argument("--static-excess-only", type=float, default=None,
                   help="also mask cells with total >= this x local median regardless of flag frequency (e.g. 2)")
    p.add_argument("--static-switch-hour", type=int, default=0,
                   help="radar change: data row (0-based) from which the static mask of this file applies; "
                        "the mask is then derived from these hours only (first pass), earlier hours get --static-before")
    p.add_argument("--static-before", default=None,
                   help="_clutterfreq.csv (e.g. of the previous year) for the static mask before --static-switch-hour")
    p.add_argument("--protect-wet", type=int, default=None,
                   help="do not flag cells with at least this many wet neighbours in the window (e.g. 16 of 24)")
    p.add_argument("--protect-min", type=float, default=0.1, help="wet threshold [mm] for --protect-wet")
    args = p.parse_args()

    cells = read_land_cells(args.cells)
    row, col, shape = pixel_grid_index(cells[["x", "y"]], cellsize=1000.0)
    out = Path(args.output)
    filter_kw = dict(
        nodata_as_dry=not args.nodata_neutral,
        wsize=args.wsize,
        tr1=args.tr1,
        n_p=args.n_p,
        tr2=args.tr2,
        use_texture=not args.no_texture,
        use_shape=not args.no_shape,
        scale_edges=not args.no_edge_scaling,
    )
    filter_kw_static = dict(filter_kw)  # static mask: always from the unprotected filter
    if args.protect_wet is not None:
        filter_kw.update(protect_wet=args.protect_wet, protect_min=args.protect_min)

    static = np.zeros(len(cells), dtype=bool)
    static_before = None
    if args.static_frequency is not None:
        if args.static_from:
            if args.static_switch_hour:
                raise ValueError("--static-from is a whole-file count; with --static-switch-hour use the first pass")
            static = static_mask_from_csv(args, cells, args.static_from)
        else:
            print("Static mask: first pass to count clutter frequencies"
                  + (f" (hours from row {args.static_switch_hour})" if args.static_switch_hour else ""), flush=True)
            n_wet0, n_flag0, total0, _ = filter_file(args, cells, row, col, shape, filter_kw_static,
                                                     skip=args.static_switch_hour)
            cells.rename(columns={"x": "rdx", "y": "rdy"}).assign(
                n_wet=n_wet0, n_clutter=n_flag0, freq=n_flag0 / np.where(n_wet0 > 0, n_wet0, np.nan), total_mm=total0
            ).to_csv(out.with_name(out.stem + "_clutterfreq_pass1.csv"), index=False, float_format="%.5g")
            static = static_mask(args, cells, n_wet0, n_flag0, total0)
        static_path = out.with_name(out.stem + "_staticmask.csv")
        cells.rename(columns={"x": "rdx", "y": "rdy"})[static].to_csv(static_path, index=False)
        print(f"Static mask: {int(static.sum())} cells, written to {static_path}", flush=True)
        if args.static_switch_hour:
            if not args.static_before:
                raise ValueError("--static-switch-hour needs --static-before")
            static_before = static_mask_from_csv(args, cells, args.static_before)
            before_path = out.with_name(out.stem + "_staticmask_before.csv")
            cells.rename(columns={"x": "rdx", "y": "rdy"})[static_before].to_csv(before_path, index=False)
            print(f"Static mask before row {args.static_switch_hour}: {int(static_before.sum())} cells, "
                  f"written to {before_path}", flush=True)

    n_wet, n_flag, total, n_hours = filter_file(args, cells, row, col, shape, filter_kw, static=static, output=out,
                                                static_before=static_before, switch=args.static_switch_hour)

    freq = cells.rename(columns={"x": "rdx", "y": "rdy"}).assign(
        n_wet=n_wet, n_clutter=n_flag, freq=n_flag / np.where(n_wet > 0, n_wet, np.nan), total_mm=total
    )
    freq_path = out.with_name(out.stem + "_clutterfreq.csv")
    freq.to_csv(freq_path, index=False, float_format="%.5g")
    print(f"Done: {n_hours} hours, {int(n_flag.sum())} cell-hours flagged by the hourly filter "
          f"({n_flag.sum() / max(n_wet.sum(), 1):.4%} of wet cell-hours), {int(static.sum())} static cells. "
          f"Frequencies: {freq_path}")


def static_mask(args, cells, n_wet0, n_flag0, total0):
    """Static clutter cells from per-cell counts: frequency criterion, optionally the excess criterion."""
    static = (n_flag0 > args.static_frequency * n_wet0) & (n_wet0 >= args.static_min_wet)
    if args.static_excess is not None:
        if total0 is None:
            print("Static mask: extra pass for the totals per cell (not in the clutterfreq file)", flush=True)
            total0 = cell_totals(args, len(cells))
        ratio = local_excess(cells["x"], cells["y"], total0, exclude=static, radius=args.static_radius)
        print(f"Static mask: {int(static.sum())} cells by frequency, "
              f"{int((static & (ratio < args.static_excess)).sum())} dropped by the excess criterion", flush=True)
        static &= ratio >= args.static_excess
    if args.static_excess_only is not None:  # large clutter blobs that part A does not flag
        if total0 is None:
            total0 = cell_totals(args, len(cells))
        ratio = local_excess(cells["x"], cells["y"], total0, exclude=static, radius=args.static_radius)
        ratio = local_excess(cells["x"], cells["y"], total0, exclude=static | (ratio >= 1.3), radius=args.static_radius)
        extra = (ratio >= args.static_excess_only) & ~static
        print(f"Static mask: {int(extra.sum())} cells added by total >= {args.static_excess_only} x local median", flush=True)
        static |= extra
    return static


def static_mask_from_csv(args, cells, path):
    freq0 = pd.read_csv(path)
    if not (freq0["cellnr"].to_numpy() == cells["cellnr"].to_numpy()).all():
        raise ValueError(f"cells in {path} do not match the cells file")
    total0 = freq0["total_mm"].to_numpy() if "total_mm" in freq0 else None
    return static_mask(args, cells, freq0["n_wet"].to_numpy(), freq0["n_clutter"].to_numpy(), total0)


def filter_file(args, cells, row, col, shape, filter_kw, static=None, output=None, skip=0,
                static_before=None, switch=0):
    """
    One pass over the data file. Returns per cell (n_wet, n_flag) of the hourly filter,
    the unfiltered total [mm] and the number of hours. With ``output`` the filtered file is written, with the
    hourly mask and the ``static`` cells replaced by args.fill (``static_before`` instead of ``static`` in rows
    before ``switch``). ``skip``: ignore the first rows (counting pass only).
    """
    n_wet = np.zeros(len(cells), dtype=np.int64)
    n_flag = np.zeros(len(cells), dtype=np.int64)
    total = np.zeros(len(cells))
    n_hours = 0
    n_fill_na = 0  # --fill mean: cells without donors up to 11x11 -> NA
    t0 = time.time()
    fout = open(output, "w", newline="") if output is not None else None
    try:
        with open(args.data, newline="") as fin:
            for _ in islice(fin, skip):
                pass
            while lines := list(islice(fin, args.chunk)):
                values = np.vstack([parse_line(line) for line in lines])
                if values.shape[1] != len(cells):
                    raise ValueError(f"{values.shape[1]} columns in data, {len(cells)} land cells in cells file")
                mask = gabella_mask_array(values * args.scale, row, col, shape, **filter_kw)
                n_wet += (values > 0).sum(axis=0)
                n_flag += mask.sum(axis=0)
                total += np.nansum(values, axis=0) * args.scale
                if fout is not None:
                    if static is None:
                        full = mask
                    elif static_before is None:
                        full = mask | static[np.newaxis, :]
                    else:
                        before = (n_hours + np.arange(len(lines)) < switch)[:, np.newaxis]
                        full = mask | np.where(before, static_before[np.newaxis, :], static[np.newaxis, :])
                    if args.fill == "mean":
                        full = full & ~np.isnan(values)  # nodata stays nodata
                        fills = neighbour_mean_fill(values, full, row, col, shape, wsize=args.fill_wsize)
                        n_fill_na += int(np.isnan(fills[full]).sum())
                    for i, (line, hour_mask) in enumerate(zip(lines, full)):
                        if hour_mask.any():
                            eol = line[len(line.rstrip("\r\n")):]
                            tokens = line.rstrip("\r\n").split(",")
                            for j in np.flatnonzero(hour_mask):
                                if args.fill == "mean":
                                    v = fills[i, j]
                                    tokens[j] = "NA" if np.isnan(v) else str(int(np.floor(v + 0.5)))
                                else:
                                    tokens[j] = args.fill
                            line = ",".join(tokens) + eol
                        fout.write(line)
                n_hours += len(lines)
                print(f"{n_hours} hours done, {int(mask.sum())} cells flagged in block, {time.time() - t0:.0f} s",
                      flush=True)
    finally:
        if fout is not None:
            fout.close()
    if fout is not None and args.fill == "mean":
        print(f"--fill mean: {n_fill_na} cell-hours without donors within 11x11 written as NA", flush=True)
    return n_wet, n_flag, total, n_hours


def cell_totals(args, n_cells):
    """Unfiltered total [mm] per cell over the whole data file."""
    total = np.zeros(n_cells)
    with open(args.data, newline="") as fin:
        for line in fin:
            total += np.nan_to_num(parse_line(line))
    return total * args.scale


if __name__ == "__main__":
    main()
