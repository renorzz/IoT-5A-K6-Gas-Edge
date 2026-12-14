# Masukan: dat/latensi_cdf.dat dan dat/latensi_ringkas.dat
# Seluruh statistik hasil dibaca secara dinamis dari dat/latensi_ringkas.dat (Bagian 12.3).
load "gnuplot/umum.gp"
set terminal pdfcairo enhanced font "Times New Roman,11" size 15.2cm,5.8cm
set output "gbr/latensi_cdf.pdf"

stats "dat/latensi_ringkas.dat" using 1:2 nooutput
n_lat = STATS_min_x
med_lat = STATS_min_y
stats "dat/latensi_ringkas.dat" using 3:4 nooutput
p95_lat = STATS_min_x
maks_lat = STATS_min_y
stats "dat/latensi_ringkas.dat" using 5 nooutput
cpu_mhz = STATS_min

set tmargin 1.4
set bmargin 3.6
set lmargin 8.8
set rmargin 2.2
set object 90 rect from graph 0,0 to graph 1,1 behind fc rgb "#FAFBFD" fillstyle solid 1.0 noborder
set xlabel "Waktu inferensi ({/Symbol m}s)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set ylabel "Proporsi kumulatif" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set yrange [0:1.06]
set ytics 0,0.2,1.0
set xrange [med_lat-1:maks_lat+1]
set xtics 1
set key right bottom font "Times New Roman,9.2"

set arrow 1 from med_lat,0 to med_lat,1.0 nohead lc rgb "#64748B" lw 1.1 dt 3
set arrow 2 from p95_lat,0 to p95_lat,1.0 nohead lc rgb "#DC2626" lw 1.3 dt 2
set arrow 3 from maks_lat,0 to maks_lat,1.0 nohead lc rgb "#64748B" lw 1.1 dt 3

set arrow 4 from med_lat+2.4,0.34 to med_lat+0.05,0.50 head filled size 0.18,18 lc rgb "#334155" lw 1.1
set label sprintf("Median = %.0f {/Symbol m}s", med_lat) at med_lat+2.5,0.34 left font "Times New Roman Bold,9.2" tc rgb "#1E293B"

set arrow 5 from p95_lat+2.2,0.82 to p95_lat+0.05,0.95 head filled size 0.18,18 lc rgb "#DC2626" lw 1.1
set label sprintf("p95 = %.0f {/Symbol m}s", p95_lat) at p95_lat+2.3,0.82 left font "Times New Roman Bold,9.2" tc rgb "#DC2626"

set arrow 6 from maks_lat-1.7,0.56 to maks_lat-0.05,0.98 head filled size 0.18,18 lc rgb "#475569" lw 1.1
set label sprintf("Maks = %.0f {/Symbol m}s", maks_lat) at maks_lat-1.8,0.56 right font "Times New Roman Bold,9.2" tc rgb "#334155"

plot "dat/latensi_cdf.dat" using 1:2 with filledcurves y1=0 fs transparent solid 0.15 noborder lc rgb "#2563EB" notitle, \
     "" using 1:2 with steps ls 1 lw 2.5 title sprintf("CDF empiris (n = %.0f, %.0f MHz)", n_lat, cpu_mhz)
