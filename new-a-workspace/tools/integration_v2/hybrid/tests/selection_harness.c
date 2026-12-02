/* SPDX-License-Identifier: GPL-2.0 */
/* Native test doubles only. This file does not load BPF or change affinity. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "new_a.h"

typedef int32_t s32;
typedef uint32_t u32;
typedef uint64_t u64;
struct cpumask { bool bits[NEW_A_MAX_CPUS]; };
struct task_struct {
	u32 pid;
	bool migration_disabled;
	struct cpumask *cpus_ptr;
};
struct result {
	s32 cpu;
	u32 tier, claims, fallback, inserts, gets, puts, prev_attempts;
	s32 fallback_prev;
	u64 fallback_flags;
};
static struct new_a_topology policy;
static struct cpumask allowed, online, idle;
static struct result result;
static int new_a_topology, previous, fallback_cpu;
static bool map_missing, fallback_idle;

#define BPF_CORE_READ(p, field) ((p)->field)
#define BPF_STRUCT_OPS(name, ...) name(__VA_ARGS__)
#define SCX_DSQ_LOCAL 0x8000000000000000ULL
#define SCX_SLICE_DFL 20000000ULL

static void *bpf_map_lookup_elem(const void *map, const void *key)
{
	(void)map; (void)key;
	return map_missing ? NULL : &policy;
}
static bool bpf_cpumask_test_cpu(u32 cpu, const struct cpumask *mask)
{
	return cpu < NEW_A_MAX_CPUS && mask->bits[cpu];
}
static bool scx_bpf_test_and_clear_cpu_idle(s32 cpu)
{
	if (cpu == previous)
		result.prev_attempts++;
	if (cpu < 0 || cpu >= NEW_A_MAX_CPUS || !idle.bits[cpu])
		return false;
	idle.bits[cpu] = false;
	result.claims++;
	return true;
}
static const struct cpumask *scx_bpf_get_online_cpumask(void)
{
	result.gets++;
	return &online;
}
static void scx_bpf_put_cpumask(const struct cpumask *mask)
{
	(void)mask;
	result.puts++;
}
static s32 scx_bpf_select_cpu_dfl(struct task_struct *p, s32 prev, u64 flags, bool *is_idle)
{
	(void)p;
	result.fallback++;
	result.fallback_prev = prev;
	result.fallback_flags = flags;
	*is_idle = fallback_idle;
	return fallback_cpu;
}
static void observe_selection(u32 tier) { result.tier = tier; }
static void scx_bpf_dsq_insert(struct task_struct *p, u64 dsq, u64 slice, u64 flags)
{
	(void)p;
	if (dsq == SCX_DSQ_LOCAL && slice == SCX_SLICE_DFL && flags == 0)
		result.inserts++;
}

/* Generated directly from each policy's real BPF source, not a second selector. */
#include "selection.inc"

struct result run_select(const struct new_a_topology *topology, const u32 *mask,
			const u32 *online_cpus, const u32 *idle_cpus, u32 nmask,
			u32 nonline, u32 nidle, s32 prev, u32 tid, u32 disabled,
			u32 missing, s32 default_cpu, u32 default_idle, u64 flags)
{
	struct task_struct task = { .pid = tid, .cpus_ptr = &allowed, .migration_disabled = disabled };
	policy = *topology;
	memset(&allowed, 0, sizeof(allowed));
	memset(&online, 0, sizeof(online));
	memset(&idle, 0, sizeof(idle));
	memset(&result, 0, sizeof(result));
	for (u32 i = 0; i < nmask; i++)
		if (mask[i] < NEW_A_MAX_CPUS) allowed.bits[mask[i]] = true;
	for (u32 i = 0; i < nonline; i++)
		if (online_cpus[i] < NEW_A_MAX_CPUS) online.bits[online_cpus[i]] = true;
	for (u32 i = 0; i < nidle; i++)
		if (idle_cpus[i] < NEW_A_MAX_CPUS) idle.bits[idle_cpus[i]] = true;
	previous = prev;
	map_missing = missing;
	fallback_cpu = default_cpu;
	fallback_idle = default_idle;
	result.cpu = llama_select_cpu(&task, prev, flags);
	return result;
}
