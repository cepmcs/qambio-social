# qambio-social

Publicación diaria automática de las tasas de [Qambio](https://play.google.com/store/apps/details?id=app.qambio) en Instagram (`@qambio.app`), de lunes a viernes a las 8:00 AM hora Caracas (Feed + Historia).

## Cómo funciona
1. `publish_daily.py --generate` consulta la API de Qambio (`QAMBIO_API_BASE`) y genera `out/diario-feed.jpg` (1080×1350), `out/diario-historia.jpg` (1080×1920) y `out/diario-caption.txt`.
2. El workflow sube `out/` a este repo público para obtener URLs HTTPS inmutables en `raw.githubusercontent.com`.
3. `publish_daily.py --publish` publica Feed + Historia mediante la API oficial de Instagram.

## Secretos requeridos en GitHub Actions
- `QAMBIO_API_BASE`: URL base de la API de tasas.
- `IG_USER_ID`: ID numérico de la cuenta profesional `@qambio.app`.
- `IG_ACCESS_TOKEN`: token de acceso con permisos de publicación.

## Prueba local
```bash
python3 publish_daily.py --generate
```
