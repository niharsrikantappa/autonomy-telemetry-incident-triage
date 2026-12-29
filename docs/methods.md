# Methods and Statistical Notes

## Denominators first

Mission completion and SLA use scheduled missions. Intervention burden uses
scheduled tasks and operating hours. Hotspots use checkpoint visits derived
from each mission's visited-checkpoint set. Restore time uses incidents.
Operator burden and cost use completed inspections.

## Intervals and comparisons

- Wilson score intervals for proportions.
- Mission-cluster bootstrap (800 resamples) for ratio KPIs.
- Two-proportion comparisons report rate difference, 95% interval, relative
  risk, odds ratio, Cohen's h, z statistic, and p-value.
- Hotspot screening uses Poisson expected counts from fleet-wide category
  rate per checkpoint visit and Benjamini-Hochberg false-discovery control.
- Minimum hotspot screen thresholds: 80 checkpoint visits and eight incidents.
- Changepoint scan is exploratory because selecting the best split inflates
  significance; pre-specified fix dates are used for confirmation.

## Risk model

Interpretable L2-regularized logistic regression implemented with NumPy.
Features are pre-dispatch only: demand, activity, congestion, network and
localization quality, lighting, dust, battery and robot health, queue delay,
route distance, checkpoint count, site/zone, shift, software version,
priority, primary checkpoint, and documented interactions. Outcome-derived
fields are explicitly forbidden. Training uses weeks 1-12; temporal testing
uses weeks 13-18. Report AUC, Brier score, calibration, precision/recall at an
operating threshold, top-decile lift, and a site-holdout stress test.

The score supports operator coverage and readiness checks. It is not causal,
not production ML, and must be recalibrated on real pilot data.

## Corrective-action ranking

Priority score equals expected base operator minutes saved per week multiplied
by evidence confidence and divided by effort units. Effectiveness is a
planning assumption. Low/base/high sensitivity uses 0.55x/1.0x/1.35x base
savings. Overlapping programs and hotspot fixes are not additive.

## Multiple comparisons and confounding

Exploratory hotspot cells remain labeled exploratory. Software rollout is
staggered by site and week, so version cohorts are calendar-confounded.
Before/after fix analyses can also be affected by demand, site mix, and
regression to the mean; validation plans therefore require exposure
denominators and guardrail metrics.
