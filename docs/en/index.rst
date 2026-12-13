Documentation
=============

This is the documentation of the code behind `Where Does the Time Go When Many Agents Search?
<../../>`_, a course project for CIS 5603 Artificial Intelligence (Temple University, Fall 2026).
The project page tells the story and shows the results; these pages say how to build, run and check
everything in the repository, and what each file and option does.

The repository has three parts:

``lg_lacam_parallel/``
   Part 1. Two patches against the public implementation of LaCAM with local guidance (LG): one adds
   timers, the other a batched, multi-threaded guidance construction whose results do not depend on the
   thread count. See :doc:`part1`.

``sc2_pathing/``
   Part 2, in Python. Scripts that measure StarCraft II through its API (:doc:`measurement`), the
   reference simulator that rebuilds what was measured (:doc:`simulator`), and 242 reference scenarios
   exported as language-independent JSON (:doc:`scenarios`).

``sim_cpp/``
   Part 2, in C++. A port of the simulator that is bit-identical to Python (:doc:`cpp`), a 1/4096
   fixed-point version that is bit-identical across compilers and operating systems (:doc:`fixed-point`),
   and deterministic OpenMP parallelism (:doc:`parallel`).

If you want to check one result without installing anything but a compiler, start with :doc:`quickstart`.

.. note::

   Source comments and the READMEs inside the repository are written in Chinese. Every command in these
   pages works as written from the repository root. A Chinese version of this documentation is linked at
   the top of the sidebar.

.. toctree::
   :caption: Getting started
   :maxdepth: 2

   quickstart
   layout

.. toctree::
   :caption: Part 1 · LaCAM
   :maxdepth: 2

   part1

.. toctree::
   :caption: Part 2 · StarCraft II
   :maxdepth: 2

   measurement
   simulator
   scenarios
   cpp
   fixed-point
   parallel
   verification

.. toctree::
   :caption: Reference
   :maxdepth: 2

   results
   api
