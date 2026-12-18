# FT Sigla demo (AI layer)
from ft.sigla import encode_note, decode_note, pack, unpack, spec_table

print(encode_note("GOAL", "ship-ft"))
print(decode_note("§★≡ship-ft¶"))
print(pack("verify then output result"))
print(unpack("§§chk≡ok¶"))

for row in spec_table()[:8]:
    print(row)
