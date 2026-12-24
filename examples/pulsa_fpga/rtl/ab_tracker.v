module ab_tracker (
    input clk,
    input rst,
    input valid_in,
    input init_track,
    input signed [15:0] meas_x,
    input signed [15:0] meas_y,
    input [7:0] alpha_q8,
    input [7:0] beta_q8,
    output reg valid_out,
    output reg signed [15:0] est_x,
    output reg signed [15:0] est_y,
    output reg signed [15:0] vel_x,
    output reg signed [15:0] vel_y
);

    wire signed [19:0] px, py;
    wire signed [19:0] rx, ry;
    wire signed [8:0] sa, sb;
    wire signed [31:0] ax, ay;
    wire signed [31:0] bx, by;
    wire signed [31:0] nx, ny;
    wire signed [31:0] nvx, nvy;

    function signed [15:0] sat16;
        input signed [31:0] value;
        begin
            if (value > 32'sd32767)
                sat16 = 16'sh7FFF;
            else if (value < -32'sd32768)
                sat16 = 16'sh8000;
            else
                sat16 = value[15:0];
        end
    endfunction

    assign px = est_x + vel_x;
    assign py = est_y + vel_y;

    assign rx = meas_x - px;
    assign ry = meas_y - py;

    assign sa = $signed({1'b0, alpha_q8});
    assign sb = $signed({1'b0, beta_q8});

    assign ax = rx * sa;
    assign ay = ry * sa;
    assign bx = rx * sb;
    assign by = ry * sb;

    assign nx  = px    + (ax >>> 8);
    assign ny  = py    + (ay >>> 8);
    assign nvx = vel_x + (bx >>> 8);
    assign nvy = vel_y + (by >>> 8);

    always @(posedge clk) begin
        if (rst) begin
            valid_out <= 1'b0;
            est_x     <= 16'sd0;
            est_y     <= 16'sd0;
            vel_x     <= 16'sd0;
            vel_y     <= 16'sd0;
        end else begin
            valid_out <= valid_in;

            if (valid_in) begin
                if (init_track) begin
                    est_x <= meas_x;
                    est_y <= meas_y;
                    vel_x <= 16'sd0;
                    vel_y <= 16'sd0;
                end else begin
                    est_x <= sat16(nx);
                    est_y <= sat16(ny);
                    vel_x <= sat16(nvx);
                    vel_y <= sat16(nvy);
                end
            end
        end
    end

endmodule
