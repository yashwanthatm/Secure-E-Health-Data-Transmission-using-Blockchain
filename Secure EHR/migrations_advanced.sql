-- Create Audit Log Table for Advanced Features
CREATE TABLE IF NOT EXISTS `securedata_2024_audit` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user` varchar(255) NOT NULL,
  `action` varchar(255) NOT NULL,
  `description` text,
  `timestamp` varchar(255) NOT NULL,
  `ip_address` varchar(45),
  PRIMARY KEY (`id`),
  KEY `user_idx` (`user`),
  KEY `timestamp_idx` (`timestamp`),
  KEY `action_idx` (`action`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=latin1;

-- Create Document Analysis Table for AI Features
CREATE TABLE IF NOT EXISTS `securedata_2024_analysis` (
  `id` int NOT NULL AUTO_INCREMENT,
  `file_uid` varchar(255) NOT NULL,
  `analysis_data` longtext,
  `summary` text,
  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `file_uid_idx` (`file_uid`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=latin1;

-- Add indexes for better performance
ALTER TABLE `securedata_2024_file` ADD KEY `user_idx` (`user`);
ALTER TABLE `securedata_2024_file` ADD KEY `filename_idx` (`filename`);
ALTER TABLE `securedata_2024_request` ADD KEY `status_idx` (`status`);
ALTER TABLE `securedata_2024_user` ADD KEY `email_idx` (`email`);
ALTER TABLE `securedata_2024_user` ADD KEY `status_idx` (`status`);
