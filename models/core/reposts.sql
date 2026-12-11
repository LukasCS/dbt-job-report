-- The same job seen again: the same id on a later day, or the same company, title and
-- country posted again within the repost window. Counted once, in postings.
select posting_id, source, run_date, 'same id seen again' as reason
from {{ ref('int_postings_ranked') }}
where id_seen > 1

union all

select posting_id, source, run_date,
    'same company, title and country ' || (published_date - previous_date) || ' day(s) after the previous posting'
from {{ ref('int_postings_ranked') }}
where id_seen = 1
  and previous_date is not null
  and published_date - previous_date <= {{ var('repost_window_days') }}
