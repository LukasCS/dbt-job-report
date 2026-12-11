-- Every raw row ends up in exactly one of postings, rejected_postings or reposts.
select raw_rows, placed
from (
    select
        (select count(*) from {{ ref('raw_postings') }}) as raw_rows,
        (select count(*) from {{ ref('postings') }})
          + (select count(*) from {{ ref('rejected_postings') }})
          + (select count(*) from {{ ref('reposts') }}) as placed
)
where raw_rows <> placed
