-- The weekly overview counts every posting once.
select weekly, total
from (
    select (select sum(postings) from {{ ref('weekly_overview') }}) as weekly,
           (select count(*) from {{ ref('postings') }}) as total
)
where weekly <> total
