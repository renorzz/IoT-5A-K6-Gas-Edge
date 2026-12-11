# Masukan: dat/latensi_cdf.dat
# Kolom: 1 latensi_us 2 proporsi_kumulatif
load "gnuplot/umum.gp"
set output "gbr/latensi_cdf.pdf"

set xlabel "Waktu inferensi di ESP32-S3 (us)"
set ylabel "Proporsi kumulatif"
set yrange [0:1.05]
# Sumbu x dipotong ke rentang terukur [490:503] us agar sebaran terlihat jelas; disebut di caption.
set xrange [490:503]
set xtics 2
set key bottom right

plot "dat/latensi_cdf.dat" using 1:2 with linespoints ls 1 title "CDF empiris (n = 1000)"
