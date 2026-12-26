select *
from (
    values
    ('Crítico'::text, 1, {{ var('critical_risk') }}::numeric(4, 3), 'Revisión inmediata'::text),
    ('Alto', 2, {{ var('high_risk') }}, 'Revisión en el día'),
    ('Medio', 3, {{ var('medium_risk') }}, 'Revisión si queda capacidad'),
    ('Bajo', 4, 0, 'Sin revisión; muestreo aleatorio')
) as levels (risk_level, risk_order, minimum_probability, action)
