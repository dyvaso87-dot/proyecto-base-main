"""Errores de dominio que GraphQL puede mostrar al cliente."""


class AuthenticationError(Exception):
    """La petición no tiene una sesión válida."""


class PermissionError(Exception):
    """La sesión no tiene el permiso requerido."""


class ValidationError(Exception):
    """La operación incumple una regla de negocio."""
