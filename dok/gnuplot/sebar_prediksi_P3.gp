# Masukan: dat/p3_sebar_co.dat, dat/p3_sebar_ch4.dat, dan dat/p3_ringkas_uji.dat
# Seluruh statistik hasil dibaca secara dinamis dari dat/p3_ringkas_uji.dat (Bagian 12.3).
load "gnuplot/umum.gp"
set terminal pdfcairo enhanced font "Times New Roman,11" size 16.6cm,7.0cm
set output "gbr/sebar_prediksi_P3.pdf"

stats "dat/p3_ringkas_uji.dat" every ::0::0 using 2:3 nooutput
mae_co = STATS_min_x
rmse_co = STATS_min_y
stats "dat/p3_ringkas_uji.dat" every ::0::0 using 5:6 nooutput
r2_co = STATS_min_x
rc_co = STATS_min_y
stats "dat/p3_ringkas_uji.dat" every ::0::0 using 7:8 nooutput
sl_co = STATS_min_x
ic_co = STATS_min_y

stats "dat/p3_ringkas_uji.dat" every ::1::1 using 2:3 nooutput
mae_ch4 = STATS_min_x
rmse_ch4 = STATS_min_y
stats "dat/p3_ringkas_uji.dat" every ::1::1 using 5:6 nooutput
r2_ch4 = STATS_min_x
rc_ch4 = STATS_min_y
stats "dat/p3_ringkas_uji.dat" every ::1::1 using 7:8 nooutput
sl_ch4 = STATS_min_x
ic_ch4 = STATS_min_y

set multiplot layout 1,2

set tmargin 2.4
set bmargin 3.6
set lmargin 7.8
set rmargin 2.0

set object 90 rect from graph 0,0 to graph 1,1 behind fc rgb "#FAFBFD" fillstyle solid 1.0 noborder
set xlabel "Konsentrasi acuan (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set ylabel "Prediksi MLP (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set xrange [-15:565]
set yrange [-15:565]
set xtics 0,100,500
set ytics 0,100,500
set key top left font "Times New Roman,8.6"
set title "(a) CO (ethylene\\_CO)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

set object 11 rect from graph 0.54,0.05 to graph 0.97,0.34 front fc rgb "#FFFFFF" fillstyle solid 0.94 border lc rgb "#CBD5E1" lw 0.7
set label 11 sprintf("R^2 = %.3f  (r = %.3f)\nMAE = %.2f ppm\nRMSE = %.2f ppm\nFit: %.2fx + %.1f", r2_co, rc_co, mae_co, rmse_co, sl_co, ic_co) at graph 0.95,0.205 right font "Times New Roman,8.5" tc rgb "#0F172A" front

plot '+' using 1:($1-rmse_co):($1+rmse_co) with filledcurves fs transparent solid 0.10 noborder lc rgb "#2563EB" title "Pita ±RMSE", \
     "dat/p3_sebar_co.dat" using 1:2 with points pt 7 ps 0.56 lc rgb "#442563EB" title "Jendela uji", \
     "dat/p3_sebar_co.dat" using 1:2 with points pt 6 ps 0.56 lw 0.30 lc rgb "#99FFFFFF" notitle, \
     x ls 9 with lines title "Ideal (y = x)", \
     sl_co*x + ic_co with lines lw 2.0 dt 4 lc rgb "#DC2626" title "Regresi linier"

unset object 11
unset label 11
set lmargin 6.8
set rmargin 1.8
set xrange [-10:300]
set yrange [-10:300]
set xtics 0,50,300
set ytics 0,50,300
set ylabel ""
set title "(b) Metana (ethylene\\_methane)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

set object 12 rect from graph 0.54,0.05 to graph 0.97,0.34 front fc rgb "#FFFFFF" fillstyle solid 0.94 border lc rgb "#CBD5E1" lw 0.7
set label 12 sprintf("R^2 = %.3f  (r = %.3f)\nMAE = %.2f ppm\nRMSE = %.2f ppm\nFit: %.2fx + %.1f", r2_ch4, rc_ch4, mae_ch4, rmse_ch4, sl_ch4, ic_ch4) at graph 0.95,0.205 right font "Times New Roman,8.5" tc rgb "#0F172A" front

plot '+' using 1:($1-rmse_ch4):($1+rmse_ch4) with filledcurves fs transparent solid 0.10 noborder lc rgb "#059669" title "Pita ±RMSE", \
     "dat/p3_sebar_ch4.dat" using 1:2 with points pt 7 ps 0.56 lc rgb "#44059669" title "Jendela uji", \
     "dat/p3_sebar_ch4.dat" using 1:2 with points pt 6 ps 0.56 lw 0.30 lc rgb "#99FFFFFF" notitle, \
     x ls 9 with lines title "Ideal (y = x)", \
     sl_ch4*x + ic_ch4 with lines lw 2.0 dt 4 lc rgb "#D97706" title "Regresi linier"

unset multiplot
