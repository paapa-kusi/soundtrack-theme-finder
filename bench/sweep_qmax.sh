#!/bin/sh
# val-only hyper-parameter sweep for the Qmax baseline (selection rule: highest val MAP)
for k in 0.05 0.15; do for g in 0.5; do python -m bench.mkmatrix qmax val kappa=$k gap=$g n_shifts=3; done; done
python -m bench.mkmatrix qmax val kappa=0.1 gap=1.0 n_shifts=3
python -m bench.mkmatrix qmax val kappa=0.1 gap=0.25 n_shifts=3
