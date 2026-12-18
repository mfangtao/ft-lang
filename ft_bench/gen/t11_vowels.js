function vowels(s){let t=0;for(const c of s)if("aeiou".includes(c))t++;return t}
console.log(vowels("hello world"))