-- Which known skills each posting asks for, found in its tags, title or description.
select distinct p.posting_id, k.skill, k.category
from {{ ref('postings') }} p
join {{ ref('skills') }} k
  on regexp_matches(p.title || ' ' || array_to_string(p.tags, ' ') || ' ' || p.description, k.pattern)
