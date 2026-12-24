" FT buffer-local settings
if exists("b:did_ftplugin")
  finish
endif
let b:did_ftplugin = 1

" Both // and # are line comments in the FT lexer.
setlocal comments=://,#
setlocal commentstring=//\ %s
setlocal suffixesadd=.ft
