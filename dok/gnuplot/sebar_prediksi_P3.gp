# Masukan: dat/p3_sebar_co.dat dan dat/p3_sebar_ch4.dat
# Kolom: 1 y_acuan 2 y_pred 3 residu
load "gnuplot/umum.gp"
set output "gbr/sebar_prediksi_P3.pdf"

set multiplot layout 1,2 title "Diagram Sebar Prediksi Model Utama MLP terhadap Acuan (Blok Uji Akhir)"

set xlabel "Acuan (ppm)"
set ylabel "Prediksi MLP (ppm)"
set xrange [0:560]
set yrange [0:560]
set key top left
set title "CO (ethylene\\_CO)"
plot "dat/p3_sebar_co.dat" using 1:2 with points pt 7 ps 0.35 lc rgb "#265C91" title "Jendela uji", \
     x ls 9 with lines title "y = x"

set xrange [0:320]
set yrange [0:320]
set title "Metana (ethylene\\_methane)"
plot "dat/p3_sebar_ch4.dat" using 1:2 with points pt 9 ps 0.35 lc rgb "#185636" title "Jendela uji", \
     x ls 9 with lines title "y = x"

unset multiplot
