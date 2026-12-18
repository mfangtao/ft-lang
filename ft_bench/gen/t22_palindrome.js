function pal(s){let r="";for(let i=0;i<s.length;i++)r=s[i]+r;return r===s}
console.log(pal("racecar")?"yes":"no")
console.log(pal("hello")?"yes":"no")