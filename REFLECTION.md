# Fanatic Reflection

## What I set out to build

I started by trying to get a fan to keep a ball floating in one place. Once that worked, I wanted to see what would happen if I changed the ball's mass or threw it across the room, so I added mass estimation and timed the recoveries. I had ideas for football and basketball too, but I dropped those and focused on getting two fans to play volleyball.

## The hardest problem

The first version of volleyball had a three-part plan. The fan would catch the ball, hold it steady, and then send it back. I did make this, but I didn't find it satisfactory since it didn't feel like volleyball at all. The fans were just catching the ball, slowing themselves down, and then throwing it back. There was no room for error, and it was really boring to watch.

I switched to a one-touch return. The fan predicts where the ball will be as it drops, moves underneath that spot, and uses a short burst of air to hit it back. In the test with error free players, the ball crossed the net at least 20 times in 30 simulated seconds without hitting the floor. That gave me a way to check the basic return with player mistakes turned off.

## What I learned
### Classes
At the start, I barely knew how to use classes. The entire project helped me understand why I would want two objects made from the same class. For example, in Volleyball itself, both fans are `VolleyPlayer` objects and follow the same rules for reading and hitting the ball. Each one still has its own side of the court, personality, and state. One can be waiting while the other is lining up a hit.

I also got better at deciding where code should go. I moved code from app into visuals once I realised I would be using the same visual code for Volleyball and could thus call it from there. In the original code itself, the tasks are organised between all the different pieces of code. For example, `Controller` is the brains behind the simulation, computing the fan's response and updating it every step. `pid` creates a PID class that is called in the controller, it takes the distance between the ball and the controller and turns it into a correction, which then tells the target how to act to get the ball under control.
### Organising work
In the beginning, I put everything: the classes, the ui, and the controller, all in the same program, making it extremely long and untidy code. With feedback and help from AI, I learnt to organise the code into different files and import only the ones necessary, so that I'd be able to read and modify the code later much more easily.
## How I used AI

I used Claude and ChatGPT for explanations, debugging, and feedback (feedback in the sense, I used AI to get an external opinion on the things I had created, so that I can get a fresh perspective and new inputs). AI also helped write and edit parts of the volleyball mode, the interface, and the tests. I did do most of the logical work myself, but since I wasn't much well versed in VPython and CSS, most of the UI and visual code were made with the help of AI.

## What I'd do differently

I'd make a more clear and structured plan on what I actually wanted to do, and actually try to stick to it. I'd also try to learn everything I needed before I started, rather than learning on the go, which made me pause the project and work on learning a lot. I would also work on making it more interactive somehow, i.e. make it more "fun-looking" to the layman's eyes.
