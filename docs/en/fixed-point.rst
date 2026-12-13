Fixed point
===========

Why
---

Lockstep multiplayer, the usual model for real-time strategy games, sends only commands between machines,
so every machine must compute bit-identical results. The floating-point port is reproducible only with
the same compiler, the same flags and the same C runtime. Changing one flag changes the output:

.. list-table::
   :header-rows: 1
   :widths: 60 20 20

   * - Build (compared with)
     - float changed
     - fixed changed
   * - MSVC ``/fp:fast /arch:AVX2`` (MSVC ``/fp:precise``)
     - 159 / 242
     - 0 / 242
   * - GCC 15 ``-O3 -ffast-math -march=native`` (MSVC)
     - 148 / 242
     - 0 / 242

StarCraft II itself stores positions on a 1/4096-cell grid: all 13,920 raw coordinates and per-loop
displacements we sampled are integer multiples of 1/4096, and a zergling moves exactly 756/4096 cells per
loop. The fixed-point version (``src/fx/``, selected with ``--fixed``) uses the same resolution, Q12.

Design
------

.. list-table::
   :header-rows: 1
   :widths: 22 34 44

   * - Part
     - Floating point
     - Fixed point
   * - Positions, radii, speeds
     - ``double``
     - Q12 ``int64_t`` (1 = 1/4096 cell). Zergling radius 0.375 = 1536; speed 2.953 / 16 → 756 per loop.
   * - Multiply, divide
     - ``a*b``, ``a/b``
     - ``mul``, ``qdiv``, ``rdiv``: rounded half away from zero (symmetric, so no drift toward −∞);
       a triple product is rounded once (``mul3``).
   * - Square root
     - ``sqrt``
     - ``isqrt_round``: Q24 sum of squares → Q12 length, rounded.
   * - Comparisons
     - compute, then compare
     - Keep Q24 intermediates unrounded where possible (projections, "distance < sum of radii").
   * - Decimal constants
     - 0.4, 1.2, 0.3, 6.2, 1.1, 0.05
     - Integer inequalities or exact fractions: same direction ``5·dot ≥ 2·|a||b|``; arrival radius
       ``6·r·√N / 5 + r``; blocked ``10·moved < 3·speed``; 6.2 → 25395, 1.1 → 4506, 0.05 → 205.
   * - Flat-map paths
     - visibility graph, clipping with a 1e-12 tolerance
     - same structure; Liang–Barsky clipping with exact fraction comparisons, no tolerance
   * - Mesh topology
     - CDT with 256-bit predicates
     - shared with the float version (see below)
   * - Mesh queries
     - float vertices
     - exact integer vertices (Q16, the CDT's internal coordinates): point location, snapping, triangle A*,
       radius shrinking, funnel and corridor re-planning are all integer.
   * - Terrain collision
     - float wall segments
     - walls regenerated from the integer vertices; push-out in integers

**Why the mesh topology can be shared.** The only floating-point steps left in building the mesh (the
walkability test at triangle centroids and the point-in-triangle test of the jump table) work on multiples
of 1/65536 below 2\ :sup:`8`; their products need at most 50 significant bits, which a double holds
exactly, so they give the same result on any IEEE 754 machine and under any flags. The insertion order
comes from the integer MT19937.

**The one floating-point instruction.** ``isqrt_floor`` takes ``(uint64)sqrt((double)x)`` as a first guess
and corrects it until ``r² ≤ x < (r+1)²``. The result is fixed by those two integer inequalities, whatever
the precision or rounding of the hardware square root. ``-DFX_PURE_INT`` replaces it with a branch-free
bit-by-bit method that uses no floating point at all; both give identical output.

.. literalinclude:: ../../sim_cpp/src/fx/fx.hpp
   :language: cpp
   :start-at: // n / d
   :end-at: inline q mul3
   :caption: sim_cpp/src/fx/fx.hpp — rounding (comments in Chinese)

Accuracy
--------

Fixed point rounds differently, so in crowded scenarios trajectories diverge from the float version (the
largest position difference is 16.3 cells, in ``eidle_choke_mine``). What matters is whether the error
against the game gets systematically worse. The yardstick is the model's own sensitivity: shift every start
position of the Python reference by −1, 0 or +1 step of 1/4096 (``perturb_noise.py``, 5 seeds) and see
how much each category moves.

.. list-table::
   :header-rows: 1
   :widths: 18 14 30 18 20

   * - Category
     - float
     - change under 1/4096 jitter (5 seeds)
     - jitter σ
     - change, fixed point
   * - count:n48
     - 3.13
     - −0.04 … +0.09
     - 0.042
     - +0.02
   * - count:n24
     - 1.66
     - −0.02 … +0.02
     - 0.013
     - −0.08
   * - hold_choke
     - 1.04
     - −0.15 … −0.07
     - 0.029
     - −0.13
   * - choke:hold
     - 0.69
     - −0.10 … +0.00
     - 0.036
     - −0.04
   * - ehold
     - 0.64
     - −0.06 … +0.04
     - 0.033
     - −0.03
   * - squeeze
     - 0.30
     - −0.01 … +0.05
     - 0.028
     - −0.01
   * - idle_push
     - 0.43
     - +0.00 … +0.24
     - 0.115
     - +0.01
   * - eidle
     - 4.46
     - −1.38 … +0.13
     - 0.548
     - −0.49

Every change lies within, or close to, the band of a single 1/4096 perturbation; ``count:n24`` is outside
it but better. Across all 39 categories, 38 moved by 0.02 cells or less.

Speed
-----

With the hardware square root as a first guess, the fixed-point version runs at 0.93–1.10× the time of the
float version. The first integer square root (bit by bit, with branches) was 1.0–1.8× slower; almost all
of the gap was the square root. 64-bit integer division was not a bottleneck on Zen 4.

Validation
----------

.. list-table::
   :header-rows: 1
   :widths: 55 45

   * - Check
     - Result
   * - Optimizations on vs. ``--naive`` (242 scenarios)
     - byte-identical
   * - ``/fp:precise`` vs. ``/fp:fast /arch:AVX2``
     - fixed 242 / 242 identical; float 159 changed
   * - Default square root vs. ``/DFX_PURE_INT``
     - 242 scenarios and 16 benchmark points identical
   * - GCC 15 on Linux (WSL 2) vs. MSVC, strict and ``-O3 -ffast-math -march=native``
     - fixed byte-identical in all modes; float 148 changed under the aggressive flags
