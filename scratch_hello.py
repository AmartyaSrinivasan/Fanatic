from vpython import sphere, box, vector, rate, color

room = box(size=vector(4,3,3), opacity = 0.15)
ball = sphere(pos=vector(0,1,0), radius=0.1, color=color.orange)
v=vector(0.1,0.2,0)
while True:
    rate(60)
    ball.pos = ball.pos + v/60