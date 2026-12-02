class DomainError(Exception):
    status_code = 400
    detail = "Erreur"

    def __init__(self, detail: str | None = None):
        super().__init__(detail or self.detail)
        self.detail = detail or self.detail


class NotFound(DomainError):
    status_code, detail = 404, "Ressource introuvable"


class NoHookAvailable(DomainError):
    status_code, detail = 409, "Plus de place disponible"


class TripNotBookable(DomainError):
    status_code, detail = 409, "Ce trajet n'est plus reservable"


class AlreadyReserved(DomainError):
    status_code, detail = 409, "Vous avez deja une reservation active sur ce trajet"


class InvalidState(DomainError):
    status_code, detail = 409, "Operation impossible dans l'etat actuel"
