#!/bin/sh
for k in 0.2 0.3; do for g in 0.25 0.5; do python -m bench.mkmatrix qmax val kappa=$k gap=$g n_shifts=3; done; done
