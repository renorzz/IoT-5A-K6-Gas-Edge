# Masukan: dat/p3_lipatan_ringkas.dat (seluruh angka dibaca dari .dat, sesuai Bagian 12.3)
load "gnuplot/umum.gp"
set terminal pdfcairo enhanced font "Times New Roman,11" size 16.6cm,6.8cm
set output "gbr/lipatan_mae_P3.pdf"

set multiplot layout 1,2

set tmargin 2.4
set bmargin 3.6
set lmargin 7.6
set rmargin 1.8

set object 90 rect from graph 0,0 to graph 1,1 behind fc rgb "#FAFBFD" fillstyle solid 1.0 noborder
set xlabel "Lipatan luar (blok waktu)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set ylabel "MAE (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set xrange [0.52:4.48]
set xtics ("1" 1, "2" 2, "3" 3, "4" 4)
set logscale y
set mytics 10
set grid ytics mytics lc rgb "#CBD5E1" lw 0.65 dt 3, lc rgb "#E2E8F0" lw 0.45 dt 3
set format y "10^{%T}"
set yrange [1:2800]
set boxwidth 0.17 absolute
set title "(a) Kampanye ethylene\\_CO" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3
set key top right font "Times New Roman,8.8"
plot "dat/p3_lipatan_ringkas.dat" using ($1-0.27):2 with boxes fs pattern 1 border lc rgb "#DC2626" lc rgb "#DC2626" title "CO (Ridge)", \
     "" using ($1-0.09):3 with boxes fs solid 0.88 border lc rgb "#1E293B" lc rgb "#2563EB" title "CO (MLP)", \
     "" using ($1+0.09):4 with boxes fs pattern 2 border lc rgb "#D97706" lc rgb "#D97706" title "C_2H_4 (Ridge)", \
     "" using ($1+0.27):5 with boxes fs solid 0.88 border lc rgb "#1E293B" lc rgb "#059669" title "C_2H_4 (MLP)", \
     "" using ($1-0.27):($2*1.45):(sprintf("%.1f",$2)) every ::0::0 with labels center font "Times New Roman Bold,8.2" tc rgb "#DC2626" notitle, \
     "" using ($1-0.09):($3*1.50):(sprintf("%.1f",$3)) every ::0::0 with labels center font "Times New Roman Bold,8.2" tc rgb "#2563EB" notitle

set lmargin 6.8
set rmargin 1.8
set ylabel ""
set title "(b) Kampanye ethylene\\_methane" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3
set yrange [1:140]
plot "dat/p3_lipatan_ringkas.dat" using ($1-0.27):6 with boxes fs pattern 1 border lc rgb "#DC2626" lc rgb "#DC2626" title "CH_4 (Ridge)", \
     "" using ($1-0.09):7 with boxes fs solid 0.88 border lc rgb "#1E293B" lc rgb "#2563EB" title "CH_4 (MLP)", \
     "" using ($1+0.09):8 with boxes fs pattern 2 border lc rgb "#D97706" lc rgb "#D97706" title "C_2H_4 (Ridge)", \
     "" using ($1+0.27):9 with boxes fs solid 0.88 border lc rgb "#1E293B" lc rgb "#059669" title "C_2H_4 (MLP)"

unset multiplot
