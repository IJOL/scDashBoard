"""The actions the web panel's page has (helpers.web.buttons).

The server takes no other press than these: what cannot be undone (eject,
self-destruct, emergency exit, jettison) is not among them, and every name is
the game's own, as tools/actions-example.json lists them. One touch is one
action, never repeated (the game's developer terms, §4): the server presses
each name once, and a press waiting for its answer takes no other.
"""

ACTIONS = frozenset("""v_master_mode_set_scm v_master_mode_set_nav v_power_set_on v_power_set_off v_power_set_thrusters_on
v_power_set_thrusters_off v_power_set_shields_on v_power_set_shields_off v_power_set_weapons_on v_power_set_weapons_off
v_toggle_landing_system v_lights_on v_lights_off v_vtol_toggle v_toggle_qdrive_engagement v_atc_request v_toggle_docking_request
v_ifcs_vector_decoupling_toggle v_ifcs_toggle_gforce_safety v_ifcs_speed_limiter_toggle v_toggle_all_doors v_toggle_all_doorlocks
v_invoke_ping toggleEquipHelmet toggle_flashlight visor_wipe pc_pit_inventory emote_wave emote_salute emote_agree emote_disagree
emote_come emote_wait emote_point emote_attention emote_clap emote_cheer emote_dance emote_laugh emote_flex emote_taunt emote_bow
emote_sit""".split())