class Ctx:
    """Sayfalara verilen ortak erişim noktası."""

    def __init__(self, settings, store, activity, brain):
        self.settings, self.store, self.activity, self.brain = settings, store, activity, brain
        self.controller = None
        self.probe = None          # Windows sorguları (sağlık kontrolü); denetleyici atar
        self.trusted = None        # güvenilir saat; denetleyici atar

    def now(self):
        return self.brain.clock()
