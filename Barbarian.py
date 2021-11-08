import random


class Barbarian:
    def __init__(self, level, name):
        hps = {1: 12, 2: 19, 3: 26, 4: 33, 5: 40}
        prof = {1: 2, 2: 2, 3: 2, 4: 2, 5: 3}
        rage = {1: 2, 2: 2, 3: 2, 4: 2, 5: 2}
        rageCount = {1: 2, 2: 2, 3: 3, 4: 3, 5: 3}
        attacks = {1: 1, 2: 1, 3: 1, 4: 1, 5: 2}
        ac = {1: 14, 2: 14, 3: 14, 4: 14, 5: 15}
        self.hp = hps[level]
        self.hpMax = hps[level]
        self.prof = prof[level]
        self.attacks = attacks[level]
        if (level >= 2):
            self.reckless = True
        else:
            self.reckless = False
        self.rageDam = rage[level]
        self.rage = False
        self.ac = ac[level]
        self.rageCount = rageCount[level]
        self.rageTimer = 10
        self.disadvantage = False
        self.initiative = random.randrange(1, 21)
        self.name = name

    def attack(self):
        if self.reckless:
            if self.hp > (self.hpMax * .5):
                self.disadvantage = True
                print(self.name + " reckless attacks")
                return max((random.randrange(1, 21) + self.prof), (random.randrange(1, 21) + self.prof))
        print(self.name + " normal attacks")
        return random.randrange(1, 21) + self.prof

    def damage(self):
        if self.rage:
            return random.randrange(1, 9) + self.rageDam
        else:
            return random.randrange(1, 9)

    def StartTurn(self):
        if self.rage:
            self.rageTimer -= 1
            if self.rageTimer == 0:
                self.rageTimer = 10
                self.rage = False
        else:
            if self.rageCount > 0:
                self.rageCount -= 1
                self.rage = True
        if self.disadvantage:
            print(self.name + " is no longer disadvantaged")
            self.disadvantage = False

    def takeDamage(self, damage):
        self.hp -= damage

    def getInit(self):
        return self.initiative

    def isPlayer(self):
        return False

    def getHp(self):
        return self.hp