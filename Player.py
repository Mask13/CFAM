import random


class Player:
    def __init__(self, hp, level, ac,name):
        self.hp = hp
        self.level = level
        self.ac = ac
        self.initiative = random.randrange(1, 21)
        self.name = name

    def heal(self, amount):
        self.hp += amount

    def getInit(self):
        return self.initiative

    def isPlayer(self):
        return True

    def getLevel(self):
        return self.level

    def getHp(self):
        return self.hp

    def getAC(self):
        return self.ac

    def takeDamage(self, damage):
        self.hp -= damage

    def getName(self):
        return self.name

