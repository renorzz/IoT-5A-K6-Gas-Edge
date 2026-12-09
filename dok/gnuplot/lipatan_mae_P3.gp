# Masukan: dat/p3_lipatan_ringkas.dat
# Kolom: 1 lipatan 2 co_base 3 co_mlp 4 eth_co_base 5 eth_co_mlp 6 ch4_base 7 ch4_mlp 8 eth_ch4_base 9 eth_ch4_mlp
load "gnuplot/umum.gp"
set output "gbr/lipatan_mae_P3.pdf"

set multiplot layout 1,2 title "MAE per Lipatan Validasi Silang Blok Waktu (Skala Logaritmik)"

set xlabel "Lipatan luar"
set ylabel "MAE (ppm)"
set xtics 1
set logscale y
set yrange [1:2000]
set title "Kampanye ethylene\\_CO"
set key top right
plot "dat/p3_lipatan_ringkas.dat" using 1:2 with linespoints ls 2 title "CO (Baseline Ridge)", \
     "" using 1:3 with linespoints ls 1 title "CO (Utama MLP)", \
     "" using 1:4 with linespoints ls 4 title "C2H4 (Baseline Ridge)", \
     "" using 1:5 with linespoints ls 3 title "C2H4 (Utama MLP)"

set title "Kampanye ethylene\\_methane"
set yrange [1:100]
plot "dat/p3_lipatan_ringkas.dat" using 1:6 with linespoints ls 2 title "CH4 (Baseline Ridge)", \
     "" using 1:7 with linespoints ls 1 title "CH4 (Utama MLP)", \
     "" using 1:8 with linespoints ls 4 title "C2H4 (Baseline Ridge)", \
     "" using 1:9 with linespoints ls 3 title "C2H4 (Utama MLP)"

unset multiplot
