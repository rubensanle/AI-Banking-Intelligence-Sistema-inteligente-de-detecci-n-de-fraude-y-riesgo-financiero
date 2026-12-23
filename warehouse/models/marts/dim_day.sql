with limits as (
    select split, min(day_number) as first_day, max(day_number) as last_day
    from {{ ref('int_transactions') }}
    group by split
)

select
    day_number::integer as day_number,
    (day_number / 7)::integer as week_number,
    (day_number % 7)::integer as day_of_week,
    coalesce(limits.split, 'gap') as split
from
    generate_series(
        (select min(first_day) from limits), (select max(last_day) from limits)
    ) as calendar (day_number)
left join limits on day_number between first_day and last_day
