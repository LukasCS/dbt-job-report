-- Raw rows missing something the report needs, each with the first reason found.
select
    posting_id, source, run_date,
    case
        when posting_id is null     then 'no source id'
        when title is null          then 'no title'
        when company is null        then 'no company'
        when country_code is null   then 'unknown country: ' || coalesce(country_raw, 'empty')
        when published_date is null then 'no publication date'
    end as reason
from {{ ref('stg_postings') }}
where posting_id is null or title is null or company is null or country_code is null or published_date is null
