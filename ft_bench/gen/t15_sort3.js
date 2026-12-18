function sort3(a,b,c){let x=a,y=b,z=c;if(x>y)[x,y]=[y,x];if(y>z)[y,z]=[z,y];if(x>y)[x,y]=[y,x];return [x,y,z]}
console.log(sort3(3,1,2))