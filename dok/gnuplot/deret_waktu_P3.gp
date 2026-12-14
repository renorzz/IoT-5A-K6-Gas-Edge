# Masukan: dat/p3_sebar_co.dat dan dat/p3_sebar_ch4.dat (1 jendela = 5 detik @ 100 Hz)
load "gnuplot/umum.gp"
set terminal pdfcairo enhanced font "Times New Roman,11" size 16.6cm,6.4cm
set output "gbr/deret_waktu_P3.pdf"

set multiplot layout 1,2

set tmargin 2.4
set bmargin 3.6
set lmargin 7.8
set rmargin 2.0

set object 90 rect from graph 0,0 to graph 1,1 behind fc rgb "#FAFBFD" fillstyle solid 1.0 noborder
set xlabel "Waktu blok uji (menit)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set ylabel "Konsentrasi (ppm)" font "Times New Roman Bold,10.5" tc rgb "#1E293B"
set xrange [40:95]
set yrange [0:600]
set xtics 40,10,90
set ytics 0,100,600
set key top right font "Times New Roman,8.6"
set title "(a) Pelacakan CO (t = 40–95 mnt)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

plot "dat/p3_sebar_co.dat" using ($0*5.0/60.0):1 with filledcurves y1=0 fs transparent solid 0.14 noborder lc rgb "#475569" notitle, \
     "" using ($0*5.0/60.0):1 with steps lw 1.6 dt 2 lc rgb "#334155" title "Acuan (referensi)", \
     "" using ($0*5.0/60.0):2 with lines lw 1.7 dt 1 lc rgb "#2563EB" title "Prediksi MLP"

set lmargin 6.8
set rmargin 1.8
set xrange [40:95]
set yrange [0:280]
set xtics 40,10,90
set ytics 0,50,250
set ylabel ""
set title "(b) Pelacakan Metana (t = 40–95 mnt)" font "Times New Roman Bold,11" tc rgb "#0F172A" offset 0,-0.3

plot "dat/p3_sebar_ch4.dat" using ($0*5.0/60.0):1 with filledcurves y1=0 fs transparent solid 0.14 noborder lc rgb "#475569" notitle, \
     "" using ($0*5.0/60.0):1 with steps lw 1.6 dt 2 lc rgb "#334155" title "Acuan (referensi)", \
     "" using ($0*5.0/60.0):2 with lines lw 1.7 dt 1 lc rgb "#059669" title "Prediksi MLP"

unset multiplot
