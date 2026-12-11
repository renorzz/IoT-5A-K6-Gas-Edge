# Masukan: dat/p3_sebar_co.dat dan dat/p3_sebar_ch4.dat
# Kolom: 1 y_acuan 2 y_pred 3 residu
load "gnuplot/umum.gp"
set output "gbr/residu_P3.pdf"

set multiplot layout 1,2 title "Sebaran Residu Prediksi Model Utama MLP (Blok Uji Akhir)"

set xlabel "Acuan (ppm)"
set ylabel "Residu = Prediksi - Acuan (ppm)"
set xrange [0:560]
set key top right
set title "CO (ethylene\\_CO)"
plot "dat/p3_sebar_co.dat" using 1:3 with points pt 7 ps 0.35 lc rgb "#265C91" title "Residu uji", \
     0 ls 9 with lines title "Residu = 0"

set xrange [0:320]
set title "Metana (ethylene\\_methane)"
plot "dat/p3_sebar_ch4.dat" using 1:3 with points pt 9 ps 0.35 lc rgb "#185636" title "Residu uji", \
     0 ls 9 with lines title "Residu = 0"

unset multiplot
