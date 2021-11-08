import Barbarian
import Player


def damageEnemey(enemy, amount):
    enemies[enemy].takeDamage(amount)
    print(enemies[enemy].getHp())


def heal(player, amount):
    players[player].heal(amount)
    print(players[player].getHp())

#make party
player1 = Player.Player(20,1,14,"player1")
player2 = Player.Player(30,2,16,"player2")
player3 = Player.Player(40,3,16,"player3")
players = [player1, player2, player3]

#make enemy party
enemy1 = Barbarian.Barbarian(1, "barb 1")
enemy2 = Barbarian.Barbarian(2, "barb 2")
enemy3 = Barbarian.Barbarian(2, "barb 3")
enemies = [enemy1, enemy2, enemy3]

#start game
#all the players and enemies in a dictionary
turnOrderPlayers = {}
for player in players:
    turnOrderPlayers[player.getInit()] = player
for player in enemies:
    turnOrderPlayers[player.getInit()] = player

#get the initatives
turnOrder = []
for i in sorted(turnOrderPlayers.keys()):
    turnOrder.append(i)

#run round
while True:
    for turn in turnOrder:
        if turnOrderPlayers[turn].isPlayer():
            PTurn = True
            print(turnOrderPlayers[turn].getName() + "'s Turn")
            while PTurn:
                action = input("A, H, D")
                if action == "A" or action == "a":
                    action = int(input("1,2,3"))
                    amount = int(input("how much?"))
                    damageEnemey(action-1, amount)
                elif action == "H" or action == "h":
                    action = int(input("1,2,3"))
                    amount = int(input("how much?"))
                    heal(action-1, amount)
                else:
                    PTurn = False
        else:
            #check if the AI is alive
            if(turnOrderPlayers[turn].hp > 0):
                turnOrderPlayers[turn].StartTurn()
                # who to attack
                maxPlayer = 0
                for player in players:
                    if maxPlayer == 0:
                        if player.hp > 0:
                            maxPlayer = player
                    if player.getLevel() > maxPlayer.getLevel():
                        if player.hp > 0:
                            maxPlayer = player
                # attack
                if (turnOrderPlayers[turn].attack() >= maxPlayer.getAC()):
                    damage = turnOrderPlayers[turn].damage()
                    maxPlayer.takeDamage(damage)
                    print(maxPlayer.getName() + " took " + str(damage) + " damage")
                else:
                    print("Missed " + maxPlayer.getName() +"!")