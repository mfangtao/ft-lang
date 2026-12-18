p Pt{x,y}

p User{name:str,age:int}

f dist2(a,b){dx=a.x-b.x dy=a.y-b.y dx*dx+dy*dy}

f greet(u){"hello "+u.name}

f main(){print(dist2(Pt{x:0,y:0},Pt{x:3,y:4})) print(greet(User{name:"ada",age:36}))}
