Analysis Views
--------------

Analysis is stored in an unstructured format and joins to the main database tables may be nebulous. 
Therefore, they are the quintessential use-case for SQL views. 
One can think of the analysis views as a set of dimension and fact tables joined together. 
The dimension columns in the analysis views are determined by their `trigger types <user_intro.html#analysis-latest-marking>`_.

--------------------------
Analysis Dimension Columns
--------------------------

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Column Name
     - Description
   * - test_station_id
     - Integer serial primary key assigned to test station
   * - test_station_name
     - Alphanumeric name assigned to test station
   * - project_id
     - Integer serial primary key assigned to project
   * - project_name
     - Name assigned to project
   * - lot_id
     - Integer serial primary key assigned to lot
   * - lot_name
     - Name assigned to lot
   * - wafer_id
     - Integer serial primary key assigned to wafer
   * - wafer_name
     - Name assigned to wafer
   * - mask_id
     - Integer serial primary key assigned to mask
   * - mask_name
     - Name assigned to mask
   * - run_id
     - Integer serial primary key assigned to run
   * - run_name
     - Name assigned to run
   * - run_timestamp
     - Time when run was created
   * - run_is_bad
     - Whether the run was marked as bad
   * - run_is_por
     - Whether the run was marked as POR
   * - device_group_id
     - Integer serial primary key assigned to device group
   * - device_group_name
     - Name assigned to device group
   * - cell_id
     - Integer serial primary key assigned to cell
   * - die_id
     - Integer serial primary key assigned to die
   * - die_x
     - Die x coordinate
   * - die_y
     - Die y coordinate
   * - device_x (only shown for measurement analysis)
     - Device x coordinate
   * - device_y (only shown for measurement analysis)
     - Device y coordinate
   * - device_id (only shown for measurement analysis)
     - Integer serial primary key assigned to device
   * - device_name (only shown for measurement analysis)
     - Name assigned to device
   * - measurement_type (only shown for measurement analysis)
     - Type of measurement
   * - measurement_is_bad (only shown for measurement analysis)
     - Whether the measurement was marked as bad
   * - measurement_is_por (only shown for measurement analysis)
     - Whether the measurement was marked as POR
   * - analysis_type
     - Analysis type asssigned (via ``measurement_analysis_type`` or ``die_analysis_type``)
   * - analysis_id
     - Integer serial primary key assigned to analysis
   * - analysis_timestamp
     - Time when analysis was created
   * - analysis_is_bad
     - Whether the analysis was marked as bad
   * - analysis_is_por
     - Whether the analysis was marked as POR
   * - analysis_is_latest
     - Whether the analysis is the latest for that function name and trigger type
   * - analysis_trigger_model
     - Analysis trigger model (i.e., die, measurement, run, etc.)
   * - measurement_id (only shown for measurement analysis)
     - Integer serial primary key assigned to measurement
   * - analysis_device_group_name (only shown for die analysis)
     - Device group name passed as the ``device_group_id`` parameter to the analysis

---------------------
Analysis Fact Columns
---------------------

====================
analysis_envelope_gc
====================

The ``analysis_envelope_gc`` table is generated from the ``envelope_gc`` analysis function. 
Each record in the table is unique per ``analysis_id``, ``measurement_id``, ``optical_in``, and ``optical_out``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - optical_in
     - Optical input port
     - Output
   * - optical_out
     - Optical output port
     - Output
   * - bandwidth_m
     - Bandwidth determined by analysis
     - Output
   * - max_power_dbm
     - Max power determined by analysis
     - Output
   * - max_wavelength_m
     - Max wavelength determined by analysis
     - Output
   * - fit_order
     - Polynomial fit order
     - Input
   * - bandwidth_db
     - Bandwidth definition based relative to peak height
     - Input
   * - peak_fit_window_m
     - Peak fit window
     - Input
   * - noise_floor_dbm
     - Noise floor to threshold including option input and output grating coupler curves
     - Input

===================
analysis_resistoriv
===================

The ``analysis_resistoriv`` table is generated from the ``resistorIV`` analysis function. 
Each record in the table is unique per ``analysis_id`` and ``measurement_id``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - iv_applied_unit
     - Whether the applied value was from a current source or a voltage source
     - Output
   * - iv_measured_unit
     - Whether the measured value was current or voltage
     - Output
   * - resistance
     - Fitted line slope
     - Output
   * - r_squared
     - Fitted line error
     - Output
   * - dr_dp
     - Fitted line slope
     - Output
   * - dr_dp_r_squared
     - Fitted line error
     - Output 
   * - resistance_zero_bias
     - Fitted line slope
     - Output
   * - r_squared_zero_bias
     - Fitted line error
     - Output
   * - dr_dp_zero_bias
     - Fitted line slope
     - Output
   * - dr_dp_r_squared_zero_bias
     - Fitted line error
     - Output
   * - n_zero_bias
     - Number of points to use to extract low-bias resistance
     - Input

================
analysis_pnrd_iv
================

The ``analysis_pnrd_iv`` table is generated from the ``pnrd_iv`` analysis function. 
Each record in the table is unique per ``analysis_id`` and ``measurement_id``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - current_latch_a
     - Current at which the switching branch passes through
     - Output
   * - current_switch_a
     - Current at which slope changes
     - Output
   * - current_hotspot_a
     - Minimum current the normal branch reaches
     - Output
   * - resistance_sc_ohm
     - Average resistance (slope) of SC branch
     - Output
   * - resistance_sc_rel_err
     - Error for resistance of SC branch
     - Output
   * - resistance_switching_ohm
     - Average resistance (slope) of switching branch
     - Output
   * - resistance_bounded_sc_ohm
     - Average resistance (slope) of bounded SC branch
     - Output
   * - resistance_sc_ohm_rsquared
     - R2 value for resistance (slope) of SC branch
     - Output
   * - resistance_bounded_sc_ohm_rsquared
     - R2 value for resistance (slope) of bounded SC branch
     - Output
   * - switching_voltage_bound
     - Window within which the switching and SC branches reside
     - Input
   * - sc_branch_current_fit_limit
     - Points within this limit are used for an initial fit of the superconducting branch
     - Input
   * - low_r_branch_split_percentile
     - Percentile of jump sizes which determines where to split off the low-R branch
     - Input
   * - normal_branch_split_percentile
     - Percentile of jump sizes which determines where to split the normal branch into segments
     - Input
   * - resistance_test_points_A
     - Bias currents at which to calculate the resistance along the low-resistivity branch
     - Input
   * - hotspot_exclusion_multiplier
     - Hotspot branch is separated from the superconducting branch by extending the zone of the superconducting branch by this multiplier times the mean.
     - Input

============================
analysis_amzi_splitter_error
============================

The ``analysis_amzi_splitter_error`` table is generated from the ``amzi_splitter_error`` analysis function. 
Each record in the table is unique per ``analysis_id`` and ``measurement_id``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - optimal_wavelength_nm
     - Represents the best or optimal wavelength for which the coupling angles of the AMZI would be minimized
     - Output
   * - r2_splitter_error_radians
     - R2 fit for the average of the coupling angle errors spanning the AMZI
     - Output
   * - center_splitter_error_radians
     - Average of the coupling angle errors spanning the AMZI at the center (or pump) wavelength
     - Output
   * - herald_splitter_error_radians
     - Average of the coupling angle errors spanning the AMZI at the herald wavelength
     - Output
   * - signal_splitter_error_radians
     - Average of the coupling angle errors spanning the AMZI at the signal wavelength
     - Output
   * - optimal_splitter_error_radians
     - Average of the coupling angle errors spanning the AMZI at the optimal wavelength
     - Output
   * - r2_cross_power_fraction
     - R2 fit for the AMZI coupler cross power fraction error
     - Output
   * - center_cross_power_fraction
     - AMZI coupler cross power fraction error at the center (or pump) wavelength
     - Output
   * - herald_cross_power_fraction
     - AMZI coupler cross power fraction error at the herald wavelength
     - Output
   * - signal_cross_power_fraction
     - AMZI coupler cross power fraction error at the signal wavelength
     - Output
   * - optimal_cross_power_fraction
     - AMZI coupler cross power fraction error at the optimal wavelength
     - Output
   * - num_samples
     - Number of samples to represent interpolated curve
     - Input
   * - polyfit_degree
     - Degree to fit the polynomial
     - Input
   * - noise_floor_dbm
     - Noise floor in dBm, needed for standalone crossings
     - Input
   * - polyfit_window_nm
     - Polynomial fit window around center wavelength
     - Input
   * - find_peaks_distance
     - Required minimal horizontal distance in samples between neighboring peaks
     - Input
   * - center_wavelength_nm
     - Center wavelength value
     - Input
   * - herald_wavelength_nm
     - Herald photon wavelength
     - Input
   * - signal_wavelength_nm
     - Signal photon wavelength
     - Input
   * - smooth_polyfit_degree
     - Degree to smooth the interpolated curve
     - Input
   * - smooth_rolling_window_nm
     - Rolling window used to smooth the interpolated curve
     - Input
   * - peak_index_clipping_factor
     - Peak index clipping factor
     - Input

============================
analysis_standalone_splitter
============================

The ``analysis_standalone_splitter`` table is generated from the ``standalone_splitter_2x2`` analysis function. 
Each record in the table is unique per ``analysis_id`` and ``measurement_id``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - optimal_wavelength_nm
     - Represents the best or optimal wavelength for which the cross port split fraction and coupling angles of the split fraction would be minimized
     - Output
   * - r2_crosstalk
     - R2 fit for the ratio of the output of the second channel to the level of the first channel
     - Output
   * - center_crosstalk_db
     - Ratio of the output of the second channel to the level of the first channel at the center (or pump) wavelength
     - Output
   * - herald_crosstalk_db
     - Ratio of the output of the second channel to the level of the first channel at the herald wavelength
     - Output
   * - signal_crosstalk_db
     - Ratio of the output of the second channel to the level of the first channel at the signal wavelength
     - Output
   * - optimal_crosstalk_db
     - Ratio of the output of the second channel to the level of the first channel at the optimal wavelength
     - Output
   * - r2_coupling_angle
     - R2 fit for the coupling angle of the standalone ratio split
     - Output
   * - center_coupling_angle_radians
     - Coupling angle of the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_coupling_angle_radians
     - Coupling angle of the standalone ratio split at the herald wavelength
     - Output
   * - signal_coupling_angle_radians
     - Coupling angle of the standalone ratio split at the signal wavelength
     - Output
   * - optimal_coupling_angle_radians
     - Coupling angle of the standalone ratio split at the optimal wavelength
     - Output
   * - r2_splitter_error
     - R2 fit for the splitter error of the standalone ratio split
     - Output
   * - center_splitter_error_radians
     - Splitter error of the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_splitter_error_radians
     - Splitter error of the standalone ratio split at the herald wavelength
     - Output
   * - signal_splitter_error_radians
     - Splitter error of the standalone ratio split at the signal wavelength
     - Output
   * - optimal_splitter_error_radians
     - Splitter error of the standalone ratio split at the optimal wavelength
     - Output
   * - r2_input_gc_diff
     - R2 fit for the difference of the input grating coupler in the standalone ratio split
     - Output
   * - center_input_gc_diff_db
     - Difference of the input grating coupler in the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_input_gc_diff_db
     - Difference of the input grating coupler in the standalone ratio split at the herald wavelength
     - Output
   * - signal_input_gc_diff_db
     - Difference of the input grating coupler in the standalone ratio split at the signal wavelength
     - Output
   * - optimal_input_gc_diff_db
     - Difference of the input grating coupler in the standalone ratio split at the optimal wavelength
     - Output
   * - r2_output_gc_diff
     - R2 fit for the difference of the output grating coupler in the standalone ratio split
     - Output
   * - center_output_gc_diff_db
     - Difference of the output grating coupler in the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_output_gc_diff_db
     - Difference of the output grating coupler in the standalone ratio split at the herald wavelength
     - Output
   * - signal_output_gc_diff_db
     - Difference of the output grating coupler in the standalone ratio split at the signal wavelength
     - Output
   * - optimal_output_gc_diff_db
     - Difference of the output grating coupler in the standalone ratio split at the optimal wavelength
     - Output
   * - r2_average_total_power
     - R2 fit for the average total power in the standalone ratio split
     - Output
   * - center_average_total_power_dbm
     - Average total power in the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_average_total_power_dbm
     - Average total power in the standalone ratio split at the herald wavelength
     - Output
   * - signal_average_total_power_dbm
     - Average total power in the standalone ratio split at the signal wavelength
     - Output
   * - optimal_average_total_power_dbm
     - Average total power in the standalone ratio split at the optimal wavelength
     - Output
   * - r2_cross_fraction_error
     - R2 fit for the cross fraction error in the standalone ratio split
     - Output
   * - center_cross_fraction_error
     - Cross fraction error in the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_cross_fraction_error
     - Cross fraction error in the standalone ratio split at the herald wavelength
     - Output
   * - signal_cross_fraction_error
     - Cross fraction error in the standalone ratio split at the signal wavelength
     - Output
   * - optimal_cross_fraction_error
     - Cross fraction error in the standalone ratio split at the optimal wavelength
     - Output
   * - r2_cross_power_fraction
     - R2 fit for the cross power fraction in the standalone ratio split
     - Output
   * - center_cross_power_fraction
     - Cross power fraction in the standalone ratio split at the center (or pump) wavelength
     - Output
   * - herald_cross_power_fraction
     - Cross power fraction in the standalone ratio split at the herald wavelength
     - Output
   * - signal_cross_power_fraction
     - Cross power fraction in the standalone ratio split at the signal wavelength
     - Output
   * - optimal_cross_power_fraction
     - Cross power fraction in the standalone ratio split at the optimal wavelength
     - Output
   * - num_samples
     - Number of samples to represent interpolated curve
     - Input
   * - polyfit_degree
     - Degree to fit the polynomial
     - Input
   * - noise_floor_dbm
     - Noise floor in dBm, needed for standalone crossings
     - Input
   * - polyfit_window_nm
     - Polynomial fit window around center wavelength
     - Input
   * - center_wavelength_nm
     - Center wavelength value
     - Input
   * - herald_wavelength_nm
     - Herald photon wavelength
     - Input
   * - signal_wavelength_nm
     - Signal photon wavelength
     - Input
   * - smooth_polyfit_degree
     - Degree to smooth the interpolated curve
     - Input
   * - smooth_rolling_window_nm
     - Rolling window used to smooth the interpolated curve
     - Input
   * - ideal_cross_split_fraction
     - Ideal cross split fraction
     - Input

=============================
analysis_small_signal_dc_vpil
=============================

The ``analysis_small_signal_dc_vpil`` table is generated from the ``small_signal_dc_vpil`` analysis function. 
Each record in the table is unique per ``analysis_id`` and ``measurement_id``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - dc_vpil_5V_Vcm
     - DC VpiL in Vcm extracted at 5V bias voltage
     - Output
   * - dc_vpil_10V_Vcm
     - DC VpiL in Vcm extracted at 10V bias voltage
     - Output
   * - dc_vpil_15V_Vcm
     - DC VpiL in Vcm extracted at 15V bias voltage
     - Output
   * - dc_vpil_20V_Vcm
     - DC VpiL in Vcm extracted at 20V bias voltage
     - Output
   * - dc_vpil_25V_Vcm
     - DC VpiL in Vcm extracted at 25V bias voltage
     - Output
   * - dc_vpil_30V_Vcm
     - DC VpiL in Vcm extracted at 30V bias voltage
     - Output
   * - r2_5V
     - R^2 returned by the linear fit to extract DC VpiL at 5V
     - Output
   * - r2_10V
     - R^2 returned by the linear fit to extract DC VpiL at 10V
     - Output
   * - r2_15V
     - R^2 returned by the linear fit to extract DC VpiL at 15V
     - Output
   * - r2_20V
     - R^2 returned by the linear fit to extract DC VpiL at 20V
     - Output
   * - r2_25V
     - R^2 returned by the linear fit to extract DC VpiL at 25V
     - Output
   * - r2_30V
     - R^2 returned by the linear fit to extract DC VpiL at 30V
     - Output
   * - fit_last_period_only
     - Whether only use the last upward and downward period in the fine-tuning voltage swing for the linear fit or all periods.
     - Input
   * - power_cutoff_dBm
     - If peak optical power is below this cutoff, the analysis will fail and raise an error.
     - Input
   * - r2_threshold
     - Data point(s) with R^2 value less than this won't be shown in the summary plots but will be saved in the output.
     - Input

============================
analysis_time_domain_ac_vpi
============================

The ``analysis_time_domain_ac_vpi`` table is generated from the ``time_domain_ac_vpi`` analysis function. 
Records in the table are not guaranteed to be unique for any column combinations as measurement test conditions 
can be repeated. 

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - ampl_error
     - Estimated error in ampl calculation.
     - Output
   * - ampl_opt
     - Fitted ampl parameter.
     - Output
   * - bias_error
     - Estimated error in bias calculation.
     - Output
   * - bias_opt
     - Fitted bias parameter.
     - Output
   * - bias_voltage_V
     - Voltage the device was poled at.
     - Output
   * - frequency_Hz
     - Frequency of driving signal.
     - Output
   * - mu_error
     - Estimated error in mu calculation.
     - Output
   * - mu_opt
     - Fitted mu parameter.
     - Output
   * - nu_error
     - Estimated error in nu calculation.
     - Output
   * - nu_opt
     - Fitted nu parameter.
     - Output
   * - phi_error
     - Estimated error in phi.
     - Output
   * - phi_opt
     - Fitted phi parameter.
     - Output
   * - poling_duration_s
     - Duration for which the device was poled.
     - Output
   * - r_squared
     - R-squared goodness of fit metric.
     - Output
   * - rel_err
     - Relative error in the norm.
     - Output
   * - rf_amp_Vpp
     - Peak-to-peak driving voltage.
     - Output
   * - rms_err
     - RMS of residual.
     - Output
   * - rms_noise
     - Estimated RMS noise, calculated after smoothing the raw data.
     - Output
   * - vpi_error_V
     - Estimated error in vpi_V calculation.
     - Output
   * - vpi_V
     - AC Vpi in volts.
     - Output
   * - vpil_Vcm
     - AC Vpi in volts in cm (if ``ps_length_cm`` is provided).
     - Output
   * - vpil_error_Vcm
     - Estimated error in vpi_Vcm calculation (if ``ps_length_cm`` is provided).
     - Output
   * - wavelength_um
     - Wavelength in microns.
     - Output
   * - downsample_points
     - Data will be downsampled to this many points for fitting.
     - Input
   * - polyorder
     - Polyorder parameter used when fitting the data.
     - Input
   * - ps_length_cm
     - Length of phase shifter.
     - Input
   * - window_radians
     - Window size parameter when fitting the data, measured in radians.
     - Input

=====================================
analysis_field_dependent_loss_cutback
=====================================

The ``analysis_field_dependent_loss_cutback`` table is generated from the ``field_dependent_loss_cutback`` analysis function. 
Each record in the table is unique per ``die_id``, ``run_id``, ``analysis_device_group_name``, and ``setpoint_num``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - setpoint_num
     - Voltage setpoint number at which the FDL data corresponds to
     - Output
   * - current_A_2wire
     - Current sensed by the SMU when the FDL data was collected
     - Output
   * - voltage_V_4wire
     - Voltage sensed by the SMU when the FDL data was collected
     - Output
   * - voltage_V_source
     - Voltage sourced by the SMU when the FDL data was collected
     - Output
   * - wavelength_m
     - Wavelenghts in meters at which the FDL data corresponds to
     - Output
   * - fdl_conf_int
     - Confidence interval of the field depedent loss extracted
     - Output
   * - fdl_dB_cm
     - Field dependent loss (dB/cm) on cutbacks at wavelengths and voltage setpoints
     - Output
   * - fdl_intercept
     - Intercepts returned from the linear fit of the cutback devices
     - Output
   * - fdl_r2
     - R^2 values returned from linear fit as indicator of fit quality
     - Output
   * - fdl_rmse
     - RMSE values returned from the linear fit as indicator fit quality
     - Output
   * - fdl_sigma
     - 1 sigma uncertainty of the field dependent loss extracted
     - Output
   * - fdl_5V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 5V DC bias
     - Output
   * - fdl_5V_signal_value
     - Field dependent loss at signal wavelength and 5V DC bias
     - Output
   * - fdl_10V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 10V DC bias
     - Output
   * - fdl_10V_signal_value
     - Field dependent loss at signal wavelength and 10V DC bias
     - Output
   * - fdl_15V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 15V DC bias
     - Output
   * - fdl_15V_signal_value
     - Field dependent loss at signal wavelength and 15V DC bias
     - Output
   * - fdl_20V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 20V DC bias
     - Output
   * - fdl_20V_signal_value
     - Field dependent loss at signal wavelength and 20V DC bias
     - Output
   * - fdl_25V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 25V DC bias
     - Output
   * - fdl_25V_signal_value
     - Field dependent loss at signal wavelength and 25V DC bias
     - Output
   * - fdl_30V_signal_r2
     - R^2 from linear fit to extract FDL at signal wavelength and 30V DC bias
     - Output
   * - fdl_30V_signal_value
     - Field dependent loss at signal wavelength and 30V DC bias
     - Output
   * - confidence_interval_percentage
     - Confidence interval percentage to use to indicate error in the FDL vs wavelength plot(s)
     - Input
   * - noise_floor_dBm
     - Specifies the lowest optical power to be consider valid data. Spectra with optical power below this value, after smoothing, will be filtered out before the linear fit
     - Input
   * - r2_threshold
     - R^2 threshold. Data point(s) with R^2 value less than this will not be shown in the output plots
     - Input
   * - smooth_polyorder
     - Polynomial order to use for smoothing the spectra
     - Input
   * - smooth_window_length
     - Number of points to use for smoothing spectra
     - Input

==============================
analysis_photostimulated_noise
==============================

The ``analysis_photostimulated_noise`` table is generated from the ``photostimulated_noise`` analysis function. 
Each record in the table is unique per ``die_id``, ``run_id``, ``analysis_device_group_name``, ``collection``, ``channel``, and ``direction``.

.. list-table::
   :header-rows: 1
   :widths: 20 60 20

   * - Column Name
     - Description
     - Input/Output
   * - collection
     - FWD or BWD
     - Output
   * - channel
     - Commonly `sig` or `hrl` (as defined by the measurement)
     - Output
   * - direction
     - FAU input port
     - Output
   * - g
     - g value in units of cps/cm/mW/GHz
     - Output
   * - g_sigma
     - g value sigma
     - Output
   * - bg_noise
     - Background noise
     - Output
   * - bg_noise_sigma
     - Background noise sigma
     - Output
   * - bg_crosstalk
     - Background crosstalk
     - Output
   * - bg_crosstalk_sigma
     - Background crosstalk sigma
     - Output
   * - darkcounts
     - Dark count rate
     - Output
   * - darkcounts_sigma
     - Dark count rate sigma
     - Output
   * - detector_efficiency
     - Detector efficiency
     - Output
   * - sig_g
     - Average g value for signal wavelength
     - Output
   * - sig_g_sigma
     - Sigma of average g value for signal wavelength
     - Output
   * - hrl_g
     - Average g value for herald wavelength
     - Output
   * - hrl_g_sigma
     - Sigma of average g value for herald wavelength
     - Output
   * - spectrum_correction
     - Correction extracted form grating envelope
     - Output
   * - reduced_chi
     - Reduced chi from fit for each set
     - Output
   * - spectrum_deembed_device
     - Device name to deembed for spectrum
     - Input
   * - extra_l0_length
     - Extra length to add to the L0 length (cm)
     - Input
