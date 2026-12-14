# umum.gp -- gaya grafik ilmiah terinspirasi ENOSE DATA (Times New Roman + panel berbingkai).
set terminal pdfcairo enhanced font "Times New Roman,11" size 16.6cm,6.8cm
set encoding utf8
set datafile separator whitespace
set datafile missing "NA"

# Bingkai penuh 4 sisi (#334155), skala mengarah ke luar, kisi halus.
set border 15 lw 1.0 lc rgb "#334155"
set tics nomirror out scale 0.50 textcolor rgb "#1E293B" font "Times New Roman,10"
set grid xtics ytics lc rgb "#CBD5E1" lw 0.6 dt 3
set key reverse Left samplen 2.0 spacing 1.15 opaque box lc rgb "#CBD5E1" lw 0.6

# Palet ilmiah kontras tinggi (aman cetak B/W melalui variasi dt & pt).
set style line 1 lc rgb "#2563EB" lw 2.2 pt 7  ps 0.85 dt 1
set style line 2 lc rgb "#DC2626" lw 2.0 pt 5  ps 0.80 dt 2
set style line 3 lc rgb "#059669" lw 2.2 pt 9  ps 0.90 dt 4
set style line 4 lc rgb "#D97706" lw 2.0 pt 11 ps 0.85 dt 5
set style line 9 lc rgb "#334155" lw 1.3 dt 2
