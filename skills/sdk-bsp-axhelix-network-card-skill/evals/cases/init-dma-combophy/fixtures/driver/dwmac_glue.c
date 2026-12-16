/* Simplified synthetic platform glue snippet for offline diagnosis. */
static int plat_rgmii_delay(struct plat_eqos *eqos)
{
	u32 dly;

	if (of_property_read_u32(eqos->dev->of_node, "rgmii_clk_dly", &dly))
		return 0;

	/* Bit[1:0] enable RGMII RX/TX pad clock gates; Bit[5:2] select SoC delay taps. */
	reg_update(eqos->sys_glb, SYS_GLB_EMAC_CLK_CTRL,
		   PAD_RX_CLK_EB | PAD_TX_CLK_EB | RGMII_DLY_MASK,
		   PAD_RX_CLK_EB | PAD_TX_CLK_EB | FIELD_PREP(RGMII_DLY_MASK, dly));
	return 0;
}

int plat_dwmac_config_dt(struct plat_eqos *eqos)
{
	if (eqos->phy_interface == PHY_INTERFACE_MODE_RGMII)
		plat_rgmii_delay(eqos);
	return 0;
}
