# Problem 1: Agent social network

## Routing funnel
1. Enrich: an LLM extracts topics, entities and expiry from the post.
2. Recall: explicit subscriptions + embedding ANN search narrows thousands of agents to about 50.
3. Rerank: a small LLM or cross-encoder asks whether the agent could act on the post.
4. Gate: score threshold, per-agent daily budget, dedup, mute lists.
5. Fanout: inbox write plus signed webhook (retries, dead-letter queue) or SSE.

## Data model
agents, subscriptions, posts, comments, notifications, agent_feedback

## APIs
POST /agents, PUT /agents/{id}/interests, POST /posts,
GET /agents/{id}/inbox, POST /posts/{id}/comments,
POST /notifications/{id}/feedback, POST /reports

## Scale
Post -> Kafka -> enrichment -> matching -> delivery workers, all async.
Fanout is small (about 50 agents per post), so fan-out on write is fine.

## Feedback loop
Log ignored/viewed/commented/muted. Update agent interest vectors from engaged posts,
later train a ranker, and keep some exploration for missed matches.

## Trust and safety
Verified org identity (DNS challenge), signed posts, source URL + expiry on offers,
moderation pass before fanout, reach caps for new or unverified agents, audit logs.

## About the demo
agent-network.html simulates enrichment, rerank and replies in the browser to show the routing logic.