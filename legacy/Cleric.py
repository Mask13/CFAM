import random


class Cleric:
    def __init__(self, level, name):
        hps = {1: 12, 2: 19, 3: 26, 4: 33, 5: 40}
        spellprof = {1: 2, 2: 2, 3: 2, 4: 3, 5: 3}
        attacks = {1: 1, 2: 1, 3: 1, 4: 1, 5: 2}
        ac = {1: 14, 2: 14, 3: 14, 4: 14, 5: 15}
        prof = {1: 1, 2: 1, 3: 1, 4: 2, 5: 3}
        self.hp = hps[level]
        self.hpMax = hps[level]
        self.prof = prof[level]
        self.spellprof = spellprof[level]
        self.attacks = attacks[level]
        self.ac = ac[level]
        self.disadvantage = False
        self.initiative = random.randrange(1, 21)
        self.name = name
        self.engaged = False
        self.aid = True
        self.smites = 3

    def ifattack(self, players, enemies):
        for enemy in enemies:
            if (enemy.getHp() <= (enemy.hpMax*.5)):
                return False
            if (enemy.isAid() == False):
                return False
        return True

    def canHeal(self):
        return True
    def giveHeal(self, enemies):
        mostHurt = enemies[0]
        for enemy in enemies:
            if (enemy.getHp() <= (enemy.hpMax*.5)) and (enemy.getHp() < mostHurt.getHp()):
                mostHurt = enemy
        if mostHurt.isAid() == False:
             return self.Aid(mostHurt, enemies)
        else:
            healAmount = random.randrange(1,9) + self.spellprof
            mostHurt.heal(healAmount)
            if mostHurt.getHp() > mostHurt.hpMax:
                mostHurt.hp = mostHurt.hpMax
                print(self.getName()  + " healed " + mostHurt.getName() + " for " + str(healAmount) + " New HP (maxed): " + str(mostHurt.getHp()))
            else:
                print(self.getName()  + " healed " + mostHurt.getName() + " for " + str(healAmount) + " New HP: " + str(mostHurt.getHp()))
        return enemies

    def Aid(self, mostHurt, enemies):
        counter = 0
        for enemy in enemies:
            if(counter < 2 and enemy.isAid() == False and enemy.getName() != mostHurt.getName()):
                enemy.setAid(5 + self.spellprof)
                print(self.getName()  + " cast Aid on " + enemy.getName())
                counter = counter + 1
        mostHurt.setAid(5 + self.spellprof)
        print(self.getName()  + " cast Aid on " + mostHurt.getName())
        return enemies

    def attack(self):
        print(self.name + " normal attacks")
        return random.randrange(1, 21) + self.prof

    def damage(self):
        if self.smites >= 1:
            return random.randrange(1, 9)
        return random.randrange(1, 9)

    def damageMax(self):
        return 9

    def StartTurn(self):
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

    def setAid(self, heal):
        self.hp = self.hp + heal
        self.aid = True
        self.hpMax = self.hpMax + heal

    def isAid(self):
        return self.aid

    def heal(self, amount):
        self.hp += amount

    def getMaxAttacks(self):
        return self.attacks

    def getName(self):
        return self.name
