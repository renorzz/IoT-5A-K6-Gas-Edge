# Masukan: dat/p3_sebar_co.dat, dat/p3_sebar_ch4.dat, dan dat/p3_ringkas_uji.dat
# Seluruh statistik hasil dibaca secara dinamis dari dat/p3_ringkas_uji.dat (Bagian 12.3).
load "gnuplot/umum.gp"
set terminal pdfcairo enhanced font "Times New Roman,11" size 16.6cm,6.4cm
set output "gbr/residu_P3.pdf"

stats "dat/p3_ringkas_uji.dat" every ::0::0 using 3:4 nooutput
rmse_co = STATS_min_x
bias_co = STATS_min_y
stats "dat/p3_ringkas_uji.dat" every ::1::1 using 3:4 nooutput
rmse_ch4 = STATS_min_x
bias_ch4 = STATS_min_y

set multiplot layout 1,2

set tmargin 2.4
set bmargin 3.6
set lmargin 7.8
set rmargin 2.0

set object 90 rect from graph 0,0 to graph 1,1 behind fc rgb "#FAFBFD" fillstyle solid 1.0 noborder
set xlabel "Konsentrasi acuan (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set ylabel "Residu = Prediksi - Acuan (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set xrange [-15:565]
set yrange [-540:540]
set xtics 0,100,500
set ytics -400,200,400
set key top right font "Times New Roman,8.6"
set title "(a) CO (ethylene\\_CO)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

set object 1 rect from -15,-rmse_co to 565,rmse_co fc rgb "#2563EB" fs transparent solid 0.10 noborder behind
set object 11 rect from graph 0.56,0.05 to graph 0.97,0.22 front fc rgb "#FFFFFF" fillstyle solid 0.94 border lc rgb "#CBD5E1" lw 0.7
set label 11 sprintf("Bias = %+.2f ppm\n±RMSE = %.2f ppm", bias_co, rmse_co) at graph 0.95,0.135 right font "Times New Roman,8.6" tc rgb "#0F172A" front

plot "dat/p3_sebar_co.dat" using 1:3 with points pt 7 ps 0.56 lc rgb "#442563EB" title "Residu uji", \
     "dat/p3_sebar_co.dat" using 1:3 with points pt 6 ps 0.56 lw 0.30 lc rgb "#99FFFFFF" notitle, \
     0 ls 9 with lines title "Nol (y = 0)", \
     bias_co with lines lw 1.6 dt 4 lc rgb "#DC2626" title "Bias rerata"

unset object 1
unset object 11
unset label 11
set lmargin 6.8
set rmargin 1.8
set xrange [-10:300]
set yrange [-220:220]
set xtics 0,50,300
set ytics -200,100,200
set ylabel ""
set title "(b) Metana (ethylene\\_methane)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

set object 2 rect from -10,-rmse_ch4 to 300,rmse_ch4 fc rgb "#059669" fs transparent solid 0.10 noborder behind
set object 12 rect from graph 0.56,0.05 to graph 0.97,0.22 front fc rgb "#FFFFFF" fillstyle solid 0.94 border lc rgb "#CBD5E1" lw 0.7
set label 12 sprintf("Bias = %+.2f ppm\n±RMSE = %.2f ppm", bias_ch4, rmse_ch4) at graph 0.95,0.135 right font "Times New Roman,8.6" tc rgb "#0F172A" front

plot "dat/p3_sebar_ch4.dat" using 1:3 with points pt 7 ps 0.56 lc rgb "#44059669" title "Residu uji", \
     "dat/p3_sebar_ch4.dat" using 1:3 with points pt 6 ps 0.56 lw 0.30 lc rgb "#99FFFFFF" notitle, \
     0 ls 9 with lines title "Nol (y = 0)", \
     bias_ch4 with lines lw 1.6 dt 4 lc rgb "#D97706" title "Bias rerata"

unset multiplot
