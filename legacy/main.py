import Barbarian
import Cleric
import Player

def insert(list, n):

    index = len(list)
    # Searching for the position
    for i in range(len(list)):
      if list[i].getInit() >= n.getInit():
        index = i
        break

    # Inserting n in the list
    if index == len(list):
      list = list[:index] + [n]
    else:
      list = list[:index] + [n] + list[index:]
    return list

def damageEnemey(enemy, amount):
    enemies[enemy].takeDamage(amount)
    print(enemies[enemy].getHp())


def heal(player, amount):
    if players[player].getHp() < 0:
        players[player].hp = 0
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
enemy4 = Cleric.Cleric(2,"Cleric 4")
enemies = [enemy1, enemy2, enemy3, enemy4]

#start game
#all the players and enemies in a dictionary
turnOrderPlayers = []
for player in players:
    turnOrderPlayers = insert(turnOrderPlayers, player)
for player in enemies:
    turnOrderPlayers = insert(turnOrderPlayers, player)

#for player in turnOrderPlayers:
    #print(player.getName())
#run round
while True:
    for currTurn in turnOrderPlayers:
        if currTurn.isPlayer():
            if currTurn.getHp() > 0:
                PTurn = True
                print(currTurn.getName() + "'s Turn")
                while PTurn:
                    action = input("A, H, D")
                    if action == "A" or action == "a":
                        action = int(input("enemy: 1,2,3,4"))
                        amount = int(input("how much?"))
                        damageEnemey(action-1, amount)
                    elif action == "H" or action == "h":
                        action = int(input("player: 1,2,3"))
                        amount = int(input("how much?"))
                        heal(action-1, amount)
                    else:
                        PTurn = False
            else:
                print(currTurn.getName() + " is dead")
        else:
            #check if the AI is alive
            if(currTurn.hp > 0):
                attions = currTurn.getMaxAttacks()
                currTurn.StartTurn()
                actions = currTurn.getMaxAttacks()
                while actions > 0:
                    attack = currTurn.ifattack(players, enemies)
                    if attack:
                        # who to attack
                        maxPlayer = 0
                        for player in players:
                            if maxPlayer == 0:
                                if player.hp > 0:
                                    maxPlayer = player
                            else:
                                if player.getLevel() > maxPlayer.getLevel():
                                    if player.hp > 0:
                                        maxPlayer = player
                        if(maxPlayer == 0):
                            print("all players are dead")
                            exit()
                        # attack
                        if (currTurn.attack() >= maxPlayer.getAC()):
                            damage = currTurn.damage()
                            maxPlayer.takeDamage(damage)
                            print(maxPlayer.getName() + " took " + str(damage) + " damage")
                        else:
                            print("Missed " + maxPlayer.getName() +"!")
                    else:
                        if(currTurn.canHeal()):
                            #who to heal
                            currTurn.giveHeal(enemies)
                    actions = actions - 1
