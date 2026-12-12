
class Player:
    def __init__(self, username: str):
        self.username = username
        self.balance = 10000
        self.health = 100
        self.energy = 100
        self.level = 1
        self.experience = 0

    def get_info(self):
        return {
            "username": self.username,
            "balance": self.balance,
            "health": self.health,
            "energy": self.energy,
            "level": self.level,
            "experience": self.experience
        }
